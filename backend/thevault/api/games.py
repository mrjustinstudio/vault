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
from ..models import Company, Console, Game, GameVersion, IgdbGame, IgdbMatch, IgdbRelated, Series, User
from ..services import igdb
from ..sources.datfiles import buckets, sort_title
from ..text import name_key
from ..words import tr
from .bounds import Offset
from .covers import covers, pictures_for
from .marks import PlayStatus, house_rating, owned_clause, ownership, play_clause, wanted_clause

router = APIRouter(tags=["games"])

MAX_PAGE = 200
REGIONS = ("na", "eu", "jp")
_IN = {"na": Game.in_na, "eu": Game.in_eu, "jp": Game.in_jp}


def _console(db: Session, slug: str) -> Console:
    c = db.scalar(select(Console).where(Console.slug == slug))
    if c is None:
        raise HTTPException(status_code=404, detail=tr("No such console."))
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


_PLAYERS = {
    "offlinemax": "offline",
    "offlinecoopmax": "offline_coop",
    "onlinemax": "online",
    "onlinecoopmax": "online_coop",
}


def name_links(db: Session, model, names: list[str]) -> dict[str, str]:
    """The page each name has here (a company or a series), by slug. The
    same name in any case wins; then the same name without "The" or "Inc.",
    when only one page has it. Names with no page are left out."""
    if not names:
        return {}
    exact: dict[str, set[str]] = {}
    keyed: dict[str, set[str]] = {}
    for name, slug in db.execute(select(model.name, model.slug)):
        exact.setdefault(name.casefold(), set()).add(slug)
        keyed.setdefault(name_key(name), set()).add(slug)
    out = {}
    for n in names:
        found = exact.get(n.casefold()) or (keyed.get(name_key(n)) if name_key(n) else None)
        if found and len(found) == 1:
            out[n] = next(iter(found))
    return out


def also_on(db: Session, c: Console, g: Game) -> list[dict]:
    """The same game on other consoles: the games matched to the same IGDB
    game, or, without a match, those with the very same title."""
    q = select(Game, Console).join(Console, Console.id == Game.console_id)
    m = db.get(IgdbMatch, g.id)
    if m is not None:
        q = q.join(IgdbMatch, IgdbMatch.game_id == Game.id).where(IgdbMatch.igdb_id == m.igdb_id)
    else:
        q = q.where(Game.sort_title == g.sort_title)
    rows = db.execute(
        q.where(Game.console_id != c.id, Game.listed.is_(True))
        .order_by(Console.released.is_(None), Console.released, Console.name, Game.sort_title, Game.id)
        .limit(40)
    ).all()
    return [
        {
            "console": {"slug": oc.slug, "name": oc.name, "short_name": oc.short_name},
            "slug": og.slug,
            "title": og.title,
            "variant": og.variant,
        }
        for og, oc in rows
    ]


# Each link IGDB keeps, read from the game that has it (forward) and from
# the game it points at (back): A lists remake R, so R is a remake of A.
_FORWARD = {
    "edition_of": "edition_of",
    "parent": "parent",
    "remake": "remakes",
    "remaster": "remasters",
    "port": "ports",
    "dlc": "dlc",
    "bundle": "bundles",
    "similar": "similar",
}
_BACK = {
    "edition_of": "editions",
    "parent": "dlc",
    "remake": "remake_of",
    "remaster": "remaster_of",
    "port": "port_of",
    "dlc": "parent",
    "bundle": "bundle_games",
}
# The order the groups show in, and how many games each shows at most.
RELATED_ORDER = (
    "edition_of",
    "parent",
    "remake_of",
    "remaster_of",
    "port_of",
    "remakes",
    "remasters",
    "ports",
    "editions",
    "dlc",
    "bundle_games",
    "bundles",
    "similar",
)
RELATED_SHOWN = 12


def related_games(db: Session, c: Console, g: Game) -> list[dict]:
    """Games IGDB links to this one that The Vault has: editions, DLC,
    remakes, remasters, ports, bundles and similar games, in groups. A game
    on several consoles shows once, on this console if it's here."""
    m = db.get(IgdbMatch, g.id)
    if m is None:
        return []
    groups: dict[str, list[int]] = {}
    for kind, other in db.execute(
        select(IgdbRelated.kind, IgdbRelated.other_id).where(IgdbRelated.igdb_id == m.igdb_id)
    ):
        if kind in _FORWARD:
            groups.setdefault(_FORWARD[kind], []).append(other)
    for kind, other in db.execute(
        select(IgdbRelated.kind, IgdbRelated.igdb_id)
        .where(IgdbRelated.other_id == m.igdb_id, IgdbRelated.kind.in_(list(_BACK)))
        .order_by(IgdbRelated.igdb_id)
    ):
        groups.setdefault(_BACK[kind], []).append(other)
    wanted = {i for ids in groups.values() for i in ids} - {m.igdb_id}
    if not wanted:
        return []
    best: dict[int, tuple[Game, Console]] = {}
    rows = db.execute(
        select(IgdbMatch.igdb_id, Game, Console)
        .join(Game, Game.id == IgdbMatch.game_id)
        .join(Console, Console.id == Game.console_id)
        .where(IgdbMatch.igdb_id.in_(wanted), Game.listed.is_(True))
        .order_by(Console.id != c.id, Console.released.is_(None), Console.released, Game.sort_title, Game.id)
    )
    for igdb_id, og, oc in rows:
        best.setdefault(igdb_id, (og, oc))
    out = []
    for kind in RELATED_ORDER:
        seen: set[int] = set()
        picked = []
        for i in groups.get(kind, []):
            if i in best and i not in seen:
                seen.add(i)
                picked.append(best[i])
        if picked:
            out.append((kind, picked[:RELATED_SHOWN]))
    cover = covers(db, [og.id for _, games in out for og, _ in games])
    return [
        {
            "kind": kind,
            "games": [
                {
                    "slug": og.slug,
                    "title": og.title,
                    "variant": og.variant,
                    "console": {"slug": oc.slug, "name": oc.name, "short_name": oc.short_name},
                    "cover": cover.get(og.id),
                }
                for og, oc in games
            ],
        }
        for kind, games in out
    ]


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
        "url": igdb.igdb_link(ig.url),
        "how": m.how,
        **{k: d.get(k) for k in ("summary", "storyline", "first_release", "scores")},
        **{
            k: d.get(k) or []
            for k in ("genres", "themes", "modes", "perspectives", "developers", "publishers", "series")
        },
        "releases": dates,
        "players": players,
        # Developers, publishers and series that have a page here.
        "links": {
            "companies": name_links(
                db, Company, [*(d.get("developers") or []), *(d.get("publishers") or [])]
            ),
            "series": name_links(db, Series, d.get("series") or []),
        },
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
    play: PlayStatus | None = None,
    offset: Offset = 0,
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
    if play is not None:
        where.append(play_clause(user, play))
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
    pictures = pictures_for(db, [g.id for g in rows])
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
                **pictures[g.id],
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
        raise HTTPException(status_code=404, detail=tr("No such game."))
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
        "also_on": also_on(db, c, g),
        "related": related_games(db, c, g),
        **ownership(db, user, [g.id], refresh=True)[g.id],
        # Everyone here who shares their ratings, together ("Our house").
        "house": house_rating(db, g.id),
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
