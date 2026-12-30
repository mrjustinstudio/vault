"""Search across everything, and series pages. Anyone signed in can use them.

Search finds consoles (by name, short name or other names like
"Famicom"), companies, series, and games by their title in any region. A
game matches when each word typed starts a word of its title; the closest titles
come first.

A series page lists the games with the series' name in their title,
console by console, until fuller game data says which games belong.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..catalog.consoles import CONSOLES
from ..db import get_session
from ..models import Company, Console, Game, Series, User
from ..sources.datfiles import sort_title
from ..words import tr
from .catalog import wikipedia_url
from .games import REGIONS
from .marks import ownership

router = APIRouter(tags=["search"])

MIN_LENGTH = 2
GAME_LIMIT = 50
OTHER_LIMIT = 20
SERIES_GAME_LIMIT = 500


def _console_link(c: Console) -> dict:
    return {"slug": c.slug, "name": c.name, "short_name": c.short_name}


def _company_link(c: Company | None) -> dict | None:
    return {"slug": c.slug, "name": c.name} if c else None


def _game_out(g: Game, c: Console) -> dict:
    return {
        "slug": g.slug,
        "title": g.title,
        "variant": g.variant,
        "console": _console_link(c),
        "regions": [r for r in REGIONS if getattr(g, f"in_{r}")],
    }


def _console_matches(text: str) -> list[str]:
    """Slugs of consoles whose names or other names hold the text: exact
    names first ("NES"), then names that start with it, then the rest."""
    t = text.lower()
    found: list[tuple[int, int, str]] = []
    for i, d in enumerate(CONSOLES):
        names = [
            n.lower() for n in (d.name, d.short, f"{d.maker} {d.short}", f"{d.maker} {d.name}", *d.aliases)
        ]
        if any(t == n for n in names):
            found.append((0, i, d.slug))
        elif any(n.startswith(t) for n in names):
            found.append((1, i, d.slug))
        elif any(t in n for n in names):
            found.append((2, i, d.slug))
    return [slug for _rank, _i, slug in sorted(found)]


def game_search(text: str):
    """For the games a search finds: the WHERE conditions, and the order
    that puts the closest titles first. Also used by api/own.py."""
    wanted = sort_title(text) or text.lower()
    words = wanted.split()
    # Each word typed starts a word of the title: "man" finds Mega Man, not Batman.
    spaced = literal(" ") + Game.sort_title
    every_word = and_(*(spaced.contains(f" {w}", autoescape=True) for w in words))
    other_name = or_(
        *(col.icontains(text, autoescape=True) for col in (Game.title_na, Game.title_eu, Game.title_jp))
    )
    where = [Game.listed.is_(True), Game.unlicensed.is_(False), or_(every_word, other_name)]
    closeness = case(
        (Game.sort_title == wanted, 0),
        (Game.sort_title.startswith(wanted, autoescape=True), 1),
        else_=2,
    )
    return where, closeness


@router.get("/search")
def search(
    q: str = Query(..., max_length=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    text = " ".join(q.split())
    empty = {"q": text, "consoles": [], "companies": [], "series": [], "games": [], "games_total": 0}
    if len(text) < MIN_LENGTH:
        return empty

    slugs = _console_matches(text)
    consoles = db.scalars(select(Console).where(Console.slug.in_(slugs))).all() if slugs else []
    order = {s: i for i, s in enumerate(slugs)}

    companies = db.scalars(
        select(Company)
        .where(Company.name.icontains(text, autoescape=True))
        .order_by(Company.name)
        .limit(OTHER_LIMIT)
    ).all()
    series = db.scalars(
        select(Series)
        .where(Series.name.icontains(text, autoescape=True))
        .order_by(Series.started.is_(None), Series.started, Series.name)
        .limit(OTHER_LIMIT)
    ).all()

    where, closeness = game_search(text)
    total = db.scalar(select(func.count(Game.id)).where(*where)) or 0
    rows = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .where(*where)
        .order_by(closeness, Game.sort_title, Console.generation, Console.name)
        .limit(GAME_LIMIT)
    ).all()
    # Each game says whether this person owns or wants it, and how a request
    # stands, the same as every other game list.
    marks = ownership(db, user, [g.id for g, _ in rows])

    return {
        **empty,
        "consoles": [
            {**_console_link(c), "kind": c.kind, "generation": c.generation, "maker": c.maker_name}
            for c in sorted(consoles, key=lambda c: order[c.slug])
        ],
        "companies": [{"slug": c.slug, "name": c.name, "country": c.country} for c in companies],
        "series": [{"slug": s.slug, "name": s.name, "started": s.started} for s in series],
        "games": [{**_game_out(g, c), **marks[g.id]} for g, c in rows],
        "games_total": total,
    }


@router.get("/series/{slug}")
def get_series(slug: str, user: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    s = db.scalar(select(Series).where(Series.slug == slug))
    if s is None:
        raise HTTPException(status_code=404, detail=tr("No such series."))
    word = sort_title(s.name)
    groups: list[dict] = []
    total = 0
    if word:
        padded = literal(" ") + Game.sort_title + literal(" ")
        where = [
            Game.listed.is_(True),
            Game.unlicensed.is_(False),
            padded.contains(f" {word} ", autoescape=True),
        ]
        total = db.scalar(select(func.count(Game.id)).where(*where)) or 0
        rows = db.execute(
            select(Game, Console)
            .join(Console, Console.id == Game.console_id)
            .where(*where)
            .order_by(Console.released.is_(None), Console.released, Console.name, Game.sort_title)
            .limit(SERIES_GAME_LIMIT)
        ).all()
        marks = ownership(db, user, [g.id for g, _ in rows])
        by_console: dict[str, dict] = {}
        for g, c in rows:
            group = by_console.get(c.slug)
            if group is None:
                group = by_console[c.slug] = {"console": _console_link(c), "games": []}
                groups.append(group)
            out = _game_out(g, c)
            group["games"].append(
                {**{k: out[k] for k in ("slug", "title", "variant", "regions")}, **marks[g.id]}
            )
    return {
        "slug": s.slug,
        "name": s.name,
        "started": s.started,
        "wikipedia_url": wikipedia_url(s.wikipedia_title),
        "developer": _company_link(db.get(Company, s.developer_id) if s.developer_id else None),
        "publisher": _company_link(db.get(Company, s.publisher_id) if s.publisher_id else None),
        "match": word,
        "games_total": total,
        "games_shown": sum(len(g["games"]) for g in groups),
        "consoles": groups,
    }
