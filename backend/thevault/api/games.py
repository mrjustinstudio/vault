"""A console's games, and one game's page. Anyone signed in can read them.

Games come from the No-Intro and Redump lists (services/games.py). Lists
show licensed games unless ``unlicensed`` is asked for; a game a newer list
dropped is left out of lists but its page still opens. Each game also says
whether the person looking owns it, wants it, or it's on the server, and
its IGDB details (with pictures while they're switched on) when it matched.
"""

from __future__ import annotations

import json
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import Console, Game, GameVersion, IgdbGame, IgdbMatch, User
from ..services import igdb
from ..sources.datfiles import buckets, sort_title
from .marks import owned_clause, ownership, wanted_clause

router = APIRouter(tags=["games"])

MAX_PAGE = 200
REGIONS = ("na", "eu", "jp")
_IN = {"na": Game.in_na, "eu": Game.in_eu, "jp": Game.in_jp}


def _console(db: Session, slug: str) -> Console:
    c = db.scalar(select(Console).where(Console.slug == slug))
    if c is None:
        raise HTTPException(status_code=404, detail="No such console.")
    return c


def game_counts(db: Session, console_id: int) -> dict[str, int]:
    """Licensed games in all and per region, and unlicensed ones."""
    listed = (Game.console_id == console_id) & Game.listed.is_(True)
    licensed = listed & Game.unlicensed.is_(False)
    row = db.execute(
        select(
            func.count(Game.id).filter(licensed),
            *(func.count(Game.id).filter(licensed & col.is_(True)) for col in _IN.values()),
            func.count(Game.id).filter(listed & Game.unlicensed.is_(True)),
        )
    ).one()
    return dict(zip(("all", *REGIONS, "unlicensed"), (n or 0 for n in row), strict=True))


def mine_counts(db: Session, console_id: int, user: User) -> dict[str, int]:
    """Licensed games this person owns, in all and per region."""
    mine = (
        (Game.console_id == console_id)
        & Game.listed.is_(True)
        & Game.unlicensed.is_(False)
        & owned_clause(user)
    )
    row = db.execute(
        select(
            func.count(Game.id).filter(mine),
            *(func.count(Game.id).filter(mine & col.is_(True)) for col in _IN.values()),
        )
    ).one()
    return dict(zip(("all", *REGIONS), (n or 0 for n in row), strict=True))


def counts_by_console(db: Session) -> dict[int, int]:
    """Licensed games per console id, for the console list."""
    rows = db.execute(
        select(Game.console_id, func.count(Game.id))
        .where(Game.listed.is_(True), Game.unlicensed.is_(False))
        .group_by(Game.console_id)
    )
    return {cid: n for cid, n in rows}


def _letter_of(first: str) -> str:
    return first.upper() if first and "a" <= first <= "z" else "#"


def _regions(g: Game) -> list[str]:
    return [r for r in REGIONS if getattr(g, f"in_{r}")]


def covers(db: Session, game_ids: list[int], size: str = "cover_small") -> dict[int, str]:
    """Cover links for games that have one, while pictures are on."""
    if not game_ids or not igdb.pictures_on(db):
        return {}
    rows = db.execute(
        select(IgdbMatch.game_id, IgdbGame.cover)
        .join(IgdbGame, IgdbGame.id == IgdbMatch.igdb_id)
        .where(IgdbMatch.game_id.in_(game_ids), IgdbGame.cover.is_not(None))
    )
    return {gid: igdb.picture_link(size, cover) for gid, cover in rows}


_PLAYERS = {
    "offlinemax": "offline",
    "offlinecoopmax": "offline_coop",
    "onlinemax": "online",
    "onlinecoopmax": "online_coop",
}


def igdb_out(db: Session, c: Console, g: Game) -> dict | None:
    """What IGDB says about a game, for its page: this console's release dates
    and player counts where IGDB has them per console."""
    m = db.get(IgdbMatch, g.id)
    ig = db.get(IgdbGame, m.igdb_id) if m is not None else None
    if ig is None:
        return None
    d = json.loads(ig.data or "{}")
    mine = {int(p) for p in (c.igdb_platforms or "").split(",") if p.isdigit()}
    releases = sorted(
        (r for r in d.get("releases", []) if r.get("platform") in mine and r.get("date")),
        key=lambda r: (r.get("when") is None, r.get("when") or 0),
    )
    seen: set[tuple] = set()
    dates = []
    for r in releases:
        key = (r.get("region"), r.get("date"))
        if key not in seen:
            seen.add(key)
            dates.append({"region": r.get("region"), "date": r.get("date")})
    modes = [p for p in d.get("players", []) if p.get("platform") in mine]
    players = None
    if modes:
        players = {out: max((p.get(k) or 0) for p in modes) for k, out in _PLAYERS.items()}
    pictures = igdb.pictures_on(db)
    return {
        "name": ig.name,
        "url": ig.url,
        "how": m.how,
        **{k: d.get(k) for k in ("summary", "storyline", "first_release", "scores")},
        **{
            k: d.get(k) or []
            for k in ("genres", "themes", "modes", "perspectives", "developers", "publishers", "series")
        },
        "releases": dates,
        "players": players,
        "videos": [
            {"name": v["name"], "url": f"https://www.youtube.com/watch?v={quote(v['id'])}"}
            for v in d.get("videos", [])
        ],
        "cover": (
            {
                "small": igdb.picture_link("cover_small", ig.cover),
                "big": igdb.picture_link("cover_big", ig.cover),
            }
            if pictures and ig.cover
            else None
        ),
        "screenshots": [
            {"med": igdb.picture_link("screenshot_med", s), "big": igdb.picture_link("screenshot_big", s)}
            for s in (d.get("screenshots", []) if pictures else [])
        ],
    }


@router.get("/consoles/{slug}/games")
def list_games(
    slug: str,
    region: Literal["all", "na", "eu", "jp"] = "all",
    letter: str | None = Query(None, max_length=1),
    q: str | None = Query(None, max_length=100),
    unlicensed: bool = False,
    show: Literal["all", "mine", "missing", "wanted"] = "all",
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=MAX_PAGE),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    c = _console(db, slug)
    where = [Game.console_id == c.id, Game.listed.is_(True)]
    if not unlicensed:
        where.append(Game.unlicensed.is_(False))
    if show == "mine":
        where.append(owned_clause(user))
    elif show == "missing":
        where.append(~owned_clause(user))
    elif show == "wanted":
        where.append(wanted_clause(user))
    if region != "all":
        where.append(_IN[region].is_(True))
    text = " ".join((q or "").split())
    if text:
        wanted = sort_title(text) or text.lower()
        where.append(
            or_(
                Game.sort_title.contains(wanted, autoescape=True),
                Game.title_na.icontains(text, autoescape=True),
                Game.title_eu.icontains(text, autoescape=True),
                Game.title_jp.icontains(text, autoescape=True),
            )
        )

    letters: dict[str, int] = {}
    first = func.substr(Game.sort_title, 1, 1)
    for ch, n in db.execute(select(first, func.count(Game.id)).where(*where).group_by(first)):
        key = _letter_of(ch or "")
        letters[key] = letters.get(key, 0) + n

    page_where = list(where)
    if letter:
        ch = letter.lower()
        if "a" <= ch <= "z":
            page_where.append(Game.sort_title.startswith(ch))
        else:
            page_where.append(~Game.sort_title.op("GLOB", is_comparison=True)("[a-z]*"))
    total = db.scalar(select(func.count(Game.id)).where(*page_where)) or 0
    rows = list(
        db.scalars(
            select(Game).where(*page_where).order_by(Game.sort_title, Game.id).offset(offset).limit(limit)
        )
    )
    versions = dict(
        db.execute(
            select(GameVersion.game_id, func.count(GameVersion.id))
            .where(GameVersion.game_id.in_([g.id for g in rows]))
            .group_by(GameVersion.game_id)
        ).all()
    )
    marks = ownership(db, user, [g.id for g in rows])
    cover = covers(db, [g.id for g in rows])
    return {
        "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
        "total": total,
        "offset": offset,
        "limit": limit,
        "letters": dict(sorted(letters.items(), key=lambda kv: (kv[0] != "#", kv[0]))),
        "counts": game_counts(db, c.id),
        "mine": mine_counts(db, c.id, user),
        "games": [
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "regions": _regions(g),
                "unlicensed": g.unlicensed,
                "versions": versions.get(g.id, 0),
                "cover": cover.get(g.id),
                **marks[g.id],
            }
            for g in rows
        ],
    }


@router.get("/consoles/{slug}/games/{game_slug}")
def get_game(
    slug: str, game_slug: str, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    c = _console(db, slug)
    g = db.scalar(select(Game).where(Game.console_id == c.id, Game.slug == game_slug))
    if g is None:
        raise HTTPException(status_code=404, detail="No such game.")
    versions = db.scalars(select(GameVersion).where(GameVersion.game_id == g.id).order_by(GameVersion.id))
    names = {r: getattr(g, f"title_{r}") for r in REGIONS}
    return {
        "slug": g.slug,
        "title": g.title,
        "variant": g.variant,
        "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
        # What the game is called where its name differs from the main title.
        "other_names": [{"region": r, "title": t} for r, t in names.items() if t and t != g.title],
        "regions": _regions(g),
        "unlicensed": g.unlicensed,
        "listed": g.listed,
        "source": g.source,
        "igdb": igdb_out(db, c, g),
        **ownership(db, user, [g.id], refresh=True)[g.id],
        "server_games_mine": user.counts_server_games,
        "versions": [
            {
                "name": v.name,
                "title": v.title,
                "regions": v.regions.split(",") if v.regions else [],
                "areas": sorted(buckets(v.regions.split(",")), key=REGIONS.index) if v.regions else [],
                "languages": v.languages.split(",") if v.languages else [],
                "revision": v.revision,
                "serial": v.serial,
                "size": v.size,
                "discs": v.discs,
                "unlicensed": v.unlicensed,
                "list": v.list_name,
            }
            for v in versions
        ],
    }
