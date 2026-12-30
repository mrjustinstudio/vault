"""Game details from IGDB: summary, genres, companies, series, scores,
release dates, players, screenshots and trailers.

Once a week (and right after the Twitch key is saved) each console's games
are read from IGDB, a page of 500 at a time, and matched to the games here
by name: IGDB's main name first, then its other names, which hold most
regional titles ("Rockman"). Only matched games are kept. A game that
matches nothing keeps its page as it was.

Pictures are fetched only when someone opens a page that shows one, and
only while they're switched on (Settings > Game data). They're kept on this
server, so each is downloaded once.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from .. import connections, urlbase
from ..catalog import launch_days
from ..catalog.consoles import BY_SLUG
from ..catalog.igdb_platforms import PLATFORMS
from ..db import SessionLocal
from ..models import Console, Game, IgdbGame, IgdbImage, IgdbMatch, IgdbRelated, LoadRun, Setting, utcnow
from ..sources import http as net
from ..sources import igdb as source
from ..sources.datfiles import sort_title
from . import facts
from .reference import picture_dir

log = logging.getLogger(__name__)

SOURCE = "igdb"
NOT_SET = source.NOT_SET
MAX_SCREENSHOTS = 6
MAX_VIDEOS = 6

# Asked for every game. These fields have been in IGDB for years.
FIELDS = (
    "name,url,summary,storyline,first_release_date,version_parent,"
    "alternative_names.name,genres.name,themes.name,game_modes.name,player_perspectives.name,"
    "involved_companies.company.name,involved_companies.developer,involved_companies.publisher,"
    "franchises.name,collections.name,cover.image_id,screenshots.image_id,videos.name,videos.video_id,"
    "total_rating,total_rating_count,aggregated_rating,aggregated_rating_count,rating,rating_count,"
    "release_dates.date,release_dates.human,release_dates.platform"
)
# Asked for only when IGDB still knows them (each is tried once per reading).
# The newer release region comes first; the older one is the fallback.
EXTRAS: tuple[tuple[str, str], ...] = (
    ("names in other languages", "game_localizations.name"),
    (
        "players",
        "multiplayer_modes.platform,multiplayer_modes.offlinemax,multiplayer_modes.offlinecoopmax,"
        "multiplayer_modes.onlinemax,multiplayer_modes.onlinecoopmax",
    ),
    ("release regions", "release_dates.release_region.region"),
    ("release regions", "release_dates.region"),
    (
        "related games",
        "similar_games,dlcs,expansions,standalone_expansions,remakes,remasters,ports,bundles,parent_game",
    ),
    ("related games", "similar_games,dlcs,expansions,parent_game"),
)

# IGDB's fields that point at other games, and what we call each link.
# version_parent (the game an edition is of) is asked for in FIELDS.
RELATED_FIELDS = {
    "similar_games": "similar",
    "dlcs": "dlc",
    "expansions": "dlc",
    "standalone_expansions": "dlc",
    "remakes": "remake",
    "remasters": "remaster",
    "ports": "port",
    "bundles": "bundle",
    "parent_game": "parent",
    "version_parent": "edition_of",
}
MAX_RELATED = 30

# IGDB's older region numbers, and its newer region names.
_REGION_NUMBERS = {
    1: "europe", 2: "north_america", 3: "australia", 4: "new_zealand", 5: "japan",
    6: "china", 7: "asia", 8: "worldwide", 9: "korea", 10: "brazil",
}  # fmt: skip
_REGION_CODES = {"north_america": "na", "europe": "eu", "japan": "jp", "worldwide": "world"}

# ---- names ----

_ROMAN = {
    "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7",
    "viii": "8", "ix": "9", "x": "10", "xi": "11", "xii": "12", "xiii": "13",
}  # fmt: skip
_SKIP_WORDS = {"and", "the"}
# Articles the lists put at the end in other languages ("Affaire Morlov, L'",
# "Clou!, Der", "40 Principales, Los - Karaoke Party").
_ARTICLES = {
    "L'", "Le", "La", "Les", "Der", "Die", "Das", "El", "Los", "Las",
    "Il", "Lo", "Gli", "De", "Het", "Een", "Un", "Une", "Ein", "Eine",
}  # fmt: skip
_LEADING_ARTICLES = {a.lower().rstrip("'") for a in _ARTICLES}
# Raise when matching changes: the next hourly check then reads IGDB again.
MATCH_VERSION = 5
# Raise when a reading keeps something new about each game, for the same.
# 2: related games.
DETAIL_VERSION = 2


def _article_first(title: str) -> str:
    """'Affaire Morlov, L'' -> 'L' Affaire Morlov' (English ones are moved by sort_title)."""
    head, dash, rest = title.partition(" - ")
    name, comma, article = head.rpartition(", ")
    if comma and name and article in _ARTICLES:
        return f"{article} {name}{dash}{rest}"
    return title


def match_key(title: str) -> str:
    """How names are compared: accents dropped, then as titles sort here
    ("Legend of Zelda, The - A Link to the Past" and "The Legend of Zelda: A
    Link to the Past" are the same)."""
    plain = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode()
    return sort_title(_article_first(plain))


def loose_key(key: str) -> str:
    """A second try when names don't match as they are: Roman numbers as
    digits, "and"/"the" left out ("Final Fantasy III" and "Final Fantasy 3"),
    and no leading article in other languages ("L'Affaire" and "Affaire")."""
    words = key.split()
    if len(words) > 1 and words[0] in _LEADING_ARTICLES:
        words = words[1:]
    return " ".join(_ROMAN.get(w, w) for w in words if w not in _SKIP_WORDS)


def game_titles(g: Game) -> list[str]:
    """A game's main title first, then its names in other regions, then each
    half of a title the list gives two names ("Big Tournament Golf ~ Neo Turf
    Masters")."""
    out = [g.title]
    for t in (g.title_na, g.title_eu, g.title_jp):
        if t and t not in out:
            out.append(t)
    for t in list(out):
        parts = t.split(" ~ ")
        if len(parts) < 2:
            continue
        for part in parts:
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


# ---- platforms ----


def _plain(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", plain)


def platforms_for(slug: str, igdb_platforms: dict[int, dict]) -> list[int]:
    """IGDB platform ids for a console: the known numbers IGDB still has, or
    else the platforms whose name is the console's name or one of its other names."""
    known = [pid for pid in PLATFORMS.get(slug, ()) if pid in igdb_platforms]
    if known or slug in PLATFORMS:
        return known
    c = BY_SLUG.get(slug)
    if c is None:
        return []
    names = {_plain(n) for n in (c.name, c.short, c.wikipedia, *c.aliases)} - {""}
    found = []
    for pid, p in igdb_platforms.items():
        theirs = {_plain(p.get("name") or ""), _plain(p.get("alternative_name") or "")}
        theirs |= {_plain(part) for part in (p.get("name") or "").split("/")}
        if names & (theirs - {""}):
            found.append(pid)
    return sorted(found)


# ---- what a page shows ----


def _names(items) -> list[str]:
    out: list[str] = []
    for item in items or []:
        name = item.get("name") if isinstance(item, dict) else None
        if isinstance(name, str) and name.strip() and name.strip() not in out:
            out.append(name.strip())
    return out


def _score(value, count) -> dict | None:
    if not isinstance(value, int | float) or not count:
        return None
    return {"score": round(value), "count": int(count)}


def _region(rd: dict) -> str | None:
    rr = rd.get("release_region")
    name = rr.get("region") if isinstance(rr, dict) else None
    if not name and isinstance(rd.get("region"), int):
        name = _REGION_NUMBERS.get(rd["region"])
    if not isinstance(name, str) or not name:
        return None
    return _REGION_CODES.get(name, name.replace("_", " ").title())


def _day(stamp) -> str | None:
    if not isinstance(stamp, int | float):
        return None
    try:
        return datetime.fromtimestamp(stamp, UTC).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def detail(row: dict) -> dict:
    """The parts of an IGDB game a page shows, from one row of its answer."""
    companies = [c for c in row.get("involved_companies") or [] if isinstance(c, dict)]

    def company_names(role: str) -> list[str]:
        return _names(c.get("company") for c in companies if c.get(role))

    releases = []
    for rd in row.get("release_dates") or []:
        if isinstance(rd, dict) and isinstance(rd.get("platform"), int):
            releases.append(
                {
                    "platform": rd["platform"],
                    "date": rd.get("human") or _day(rd.get("date")),
                    "when": rd.get("date") if isinstance(rd.get("date"), int) else None,
                    "region": _region(rd),
                }
            )
    players = []
    for mm in row.get("multiplayer_modes") or []:
        if isinstance(mm, dict):
            players.append(
                {
                    "platform": mm.get("platform"),
                    **{k: mm.get(k) for k in ("offlinemax", "offlinecoopmax", "onlinemax", "onlinecoopmax")},
                }
            )
    videos = [
        {"name": (v.get("name") or "Video").strip(), "id": v["video_id"]}
        for v in row.get("videos") or []
        if isinstance(v, dict)
        and isinstance(v.get("video_id"), str)
        and re.fullmatch(r"[\w-]{6,20}", v["video_id"])
    ]
    shots = [
        s["image_id"]
        for s in row.get("screenshots") or []
        if isinstance(s, dict) and isinstance(s.get("image_id"), str) and IMAGE_RE.match(s["image_id"])
    ]
    return {
        "summary": (row.get("summary") or "").strip() or None,
        "storyline": (row.get("storyline") or "").strip() or None,
        "first_release": _day(row.get("first_release_date")),
        "genres": _names(row.get("genres")),
        "themes": _names(row.get("themes")),
        "modes": _names(row.get("game_modes")),
        "perspectives": _names(row.get("player_perspectives")),
        "developers": company_names("developer"),
        "publishers": company_names("publisher"),
        "series": sorted(set(_names(row.get("franchises")) + _names(row.get("collections"))), key=str.lower),
        "scores": {
            "critics": _score(row.get("aggregated_rating"), row.get("aggregated_rating_count")),
            "players": _score(row.get("rating"), row.get("rating_count")),
        },
        "releases": releases,
        "players": players,
        "screenshots": shots[:MAX_SCREENSHOTS],
        "videos": videos[:MAX_VIDEOS],
    }


def related(row: dict) -> list[tuple[str, int]]:
    """(kind, other IGDB id) for each game this one points at, at most
    MAX_RELATED of each kind."""
    me = row.get("id")
    out: dict[tuple[str, int], None] = {}
    per_kind: dict[str, int] = {}
    for field, kind in RELATED_FIELDS.items():
        value = row.get(field)
        ids = value if isinstance(value, list) else [value]
        for other in ids:
            if isinstance(other, dict):
                other = other.get("id")
            if not isinstance(other, int) or isinstance(other, bool) or other == me or (kind, other) in out:
                continue
            if per_kind.get(kind, 0) >= MAX_RELATED:
                break
            out[(kind, other)] = None
            per_kind[kind] = per_kind.get(kind, 0) + 1
    return list(out)


def _cover(row: dict) -> str | None:
    cover = row.get("cover")
    image = cover.get("image_id") if isinstance(cover, dict) else None
    return image if isinstance(image, str) and IMAGE_RE.match(image) else None


# ---- matching ----


NEAR = "near"


def _row_names(row: dict) -> list[tuple[str, str]]:
    """Every name IGDB gives a game: its main name, then its other names."""
    named = [(row.get("name"), "name")]
    named += [(a.get("name"), "other") for a in row.get("alternative_names") or [] if isinstance(a, dict)]
    named += [(a.get("name"), "other") for a in row.get("game_localizations") or [] if isinstance(a, dict)]
    return [(name, how) for name, how in named if isinstance(name, str)]


def _main_part(name: str) -> str | None:
    """A name without its subtitle ("Arena: Maze of Death" -> "Arena"), or
    None when it has none."""
    cuts = [i for i in (name.find(": "), name.find(" - ")) if i > 0]
    return name[: min(cuts)] if cuts else None


def _index(rows: list[dict]) -> tuple[dict[str, list[tuple[dict, str]]], dict[str, list[tuple[dict, str]]]]:
    """IGDB rows by exact key and by loose key, each with how it was named."""
    exact: dict[str, list[tuple[dict, str]]] = {}
    loose: dict[str, list[tuple[dict, str]]] = {}
    for row in rows:
        seen: set[str] = set()
        for name, how in _row_names(row):
            key = match_key(name)
            if not key or key in seen:
                continue
            seen.add(key)
            exact.setdefault(key, []).append((row, how))
            loose.setdefault(loose_key(key), []).append((row, how))
    return exact, loose


def _best(found: list[tuple[int, dict, str]]) -> tuple[dict, str]:
    """The likeliest of several IGDB games: found by the main title, by
    IGDB's main name, not a re-release of another, released first."""

    def rank(item: tuple[int, dict, str]):
        title_rank, row, how = item
        when = row.get("first_release_date")
        return (
            title_rank,
            how != "name",
            row.get("version_parent") is not None,
            when if isinstance(when, int) else 1 << 62,
            row.get("id") or 0,
        )

    _, row, how = min(found, key=rank)
    return row, how


def _near_index(rows: list[dict]) -> tuple[dict[str, set[int]], dict[str, set[int]], dict[str, set[int]]]:
    """IGDB rows by the shorter forms of their names:
    - the last 3 or more words, for a name with something in front
      ("James Bond 007: Agent Under Fire" -> "007 agent under fire");
    - the name without its subtitle ("Arch Rivals: A Basketbrawl!" -> "arch rivals");
    - the subtitle alone ("Videocart-12: Baseball" -> "baseball")."""
    ends: dict[str, set[int]] = {}
    heads: dict[str, set[int]] = {}
    tails: dict[str, set[int]] = {}
    for row in rows:
        rid = row.get("id")
        if not isinstance(rid, int):
            continue
        for name, _ in _row_names(row):
            words = match_key(name).split()
            for i in range(1, len(words) - 2):
                ends.setdefault(" ".join(words[i:]), set()).add(rid)
            head = _main_part(name)
            if head and (key := match_key(head)):
                heads.setdefault(key, set()).add(rid)
            if ": " in name and (key := match_key(name.rsplit(": ", 1)[1])):
                tails.setdefault(key, set()).add(rid)
    return ends, heads, tails


YEAR = 365 * 24 * 3600  # seconds
RERELEASE_AFTER = 3 * YEAR


def _dates(row: dict) -> list[tuple[object, int]]:
    """(platform, date) for each dated release IGDB gives a game."""
    return [
        (rd.get("platform"), rd["date"])
        for rd in row.get("release_dates") or []
        if isinstance(rd, dict) and isinstance(rd.get("date"), int)
    ]


def _launch(rows: list[dict], platform_ids: set[int] | None, known_day: str | None = None) -> int | None:
    """When this console came out: its first launch day where that is known
    to the day or the month (``known_day``, YYYY-MM-DD, the 1st for a
    month: launch_days.first_day), or else about then from its
    earliest releases in IGDB, skipping the first 1% in case of a mistyped
    year."""
    if not platform_ids:
        return None
    if known_day and len(known_day) == 10:
        try:
            day = datetime.strptime(known_day, "%Y-%m-%d").replace(tzinfo=UTC)
            return int(day.timestamp())
        except ValueError:
            pass
    here = sorted(d for row in rows for p, d in _dates(row) if p in platform_ids)
    return here[len(here) // 100] if here else None


def _new_here(row: dict, platform_ids: set[int] | None, launch: int | None = None) -> bool:
    """False when the game looks like a much older one sold again on this
    console (Crash Bandicoot on the PSP's store, Harvest Moon on the Wii's):
    it came out over a year before the console did, and not on this console
    within 3 years of that. A game IGDB gives no dates for is kept. Without
    the console's numbers, nothing is ruled out."""
    if not platform_ids:
        return True
    dates = _dates(row)
    first = row.get("first_release_date")
    if not isinstance(first, int):
        first = min((d for _, d in dates), default=None)
    if first is None or (launch is not None and first >= launch - YEAR):
        return True
    here = [d for p, d in dates if p in platform_ids]
    return bool(here) and min(here) - first <= RERELEASE_AFTER


def _near_ids(
    g: Game,
    exact: dict,
    ends: dict,
    heads: dict,
    tails: dict,
    platform_ids: set[int] | None = None,
    launch: int | None = None,
) -> set[int]:
    """IGDB games whose name is a shorter or longer form of one of this game's.
    Short, everyday names ("Soccer") need more words before they count.

    A pack of two ("Rainbow Six - Rogue Spear + Mission Pack - Urban
    Operations") is first looked for by the game it starts with, so it
    isn't taken for the series name in front ("Rainbow Six")."""
    first: set[int] = set()
    for title in game_titles(g):
        parts = title.split(" + ")
        if len(parts) == 2 and (key := match_key(parts[0])):
            first |= {row["id"] for row, _ in exact.get(key, []) if isinstance(row.get("id"), int)}
    if first:
        return first
    ids: set[int] = set()
    for title in game_titles(g):
        key = match_key(title)
        if not key:
            continue
        words = len(key.split())
        if words >= 3:
            ids |= ends.get(key, set())
        if words >= 2:
            ids |= heads.get(key, set())
        if words >= 2 or len(key) >= 6:
            ids |= tails.get(key, set())
        # This game's name without its subtitle is often a famous older game
        # ("Crash Bandicoot - Gatchanko World"), so one sold again on this
        # console long after it first came out doesn't count.
        head = _main_part(title)
        if head and len((head_key := match_key(head)).split()) >= 2:
            ids |= {
                row["id"]
                for row, _ in exact.get(head_key, [])
                if isinstance(row.get("id"), int) and _new_here(row, platform_ids, launch)
            }
    return ids


def match(
    games: list[Game], rows: list[dict], platform_ids: list[int] | None = None, launch_day: str | None = None
) -> dict[int, tuple[dict, str]]:
    """Games here -> (IGDB row, "name", "other" or "near"). Names are tried as
    they are first; the loose form only for games with no match at all.

    Then, for games still without one, a similar name ("near"): IGDB's name
    with something more in front ("James Bond 007: Agent Under Fire" for "007
    - Agent Under Fire"), or one of the two without its subtitle ("Baseball
    Stars" for "Baseball Stars - Pocket Sports Series"; not a much older game
    sold again on this console, ``platform_ids``, which came out on
    ``launch_day`` where that is known). It counts
    only when it leads to exactly one IGDB game, and no other game on this
    console has that IGDB game."""
    exact, loose = _index(rows)
    out: dict[int, tuple[dict, str]] = {}
    for g in games:
        keys = [match_key(t) for t in game_titles(g)]
        found = [(i, row, how) for i, k in enumerate(keys) if k for row, how in exact.get(k, [])]
        if not found:
            found = [
                (i, row, how) for i, k in enumerate(keys) if k for row, how in loose.get(loose_key(k), [])
            ]
        if found:
            out[g.id] = _best(found)

    unmatched = [g for g in games if g.id not in out]
    if not unmatched:
        return out
    ends, heads, tails = _near_index(rows)
    by_id = {row["id"]: row for row in rows if isinstance(row.get("id"), int)}
    taken = {row.get("id") for row, _ in out.values()}
    near: dict[int, int] = {}
    here = set(platform_ids) if platform_ids else None
    launch = _launch(rows, here, launch_day)
    for g in unmatched:
        ids = _near_ids(g, exact, ends, heads, tails, here, launch)
        if len(ids) == 1:
            near[g.id] = next(iter(ids))
    claims: dict[int, int] = {}
    for rid in near.values():
        claims[rid] = claims.get(rid, 0) + 1
    for gid, rid in near.items():
        if claims[rid] == 1 and rid not in taken:
            out[gid] = (by_id[rid], NEAR)
    return out


# ---- the weekly reading ----


def configured() -> bool:
    return connections.igdb().ready


def matching_changed() -> bool:
    """True when the last good reading matched games an older way, or kept
    less about each game, so it's read again now instead of waiting for the
    week."""
    with SessionLocal() as db:
        counts = db.scalar(
            select(LoadRun.counts)
            .where(LoadRun.source == SOURCE, LoadRun.ok.is_(True))
            .order_by(LoadRun.finished_at.desc())
            .limit(1)
        )
    if counts is None:
        return False
    try:
        said = json.loads(counts)
        return said.get("match_version") != MATCH_VERSION or said.get("detail_version") != DETAIL_VERSION
    except (ValueError, AttributeError):
        return True


def _usable_extras(igdb: source.Igdb, problems: list[str]) -> list[str]:
    """Try each extra once; keep what IGDB still understands."""
    kept: list[str] = []
    have: set[str] = set()
    for label, fields in EXTRAS:
        if label in have:
            continue
        try:
            igdb.query("games", f"fields {fields}; limit 1;")
        except source.BadQuery as e:
            log.info("IGDB no longer has %s (%s)", label, e)
            continue
        kept.append(fields)
        have.add(label)
    for label in sorted({label for label, _ in EXTRAS} - have):
        problems.append(f"IGDB no longer gives {label}, so pages go without them.")
    return kept


def _unmatched_line(name: str, missing: list[str], total: int, shown: int = 8) -> str:
    sample = "; ".join(sorted(missing, key=str.lower)[:shown])
    more = f"; and {len(missing) - shown} more" if len(missing) > shown else ""
    return f"{name}: {len(missing)} of {total} games found no match on IGDB: {sample}{more}"


def save_console(
    db: Session, console: Console, found: dict[int, tuple[dict, str]], platform_ids: list[int]
) -> None:
    """Replace one console's matches, and keep each matched IGDB game's details."""
    rows = {row["id"]: row for row, _ in found.values() if isinstance(row.get("id"), int)}
    now = utcnow()
    for igdb_id, row in rows.items():
        values = {
            "name": str(row.get("name") or "")[:500],
            "url": igdb_link(row.get("url")),
            "cover": _cover(row),
            "data": source.dumps(detail(row)),
            "read_at": now,
        }
        kept = db.get(IgdbGame, igdb_id)
        if kept is None:
            db.add(IgdbGame(id=igdb_id, **values))
        else:
            for k, v in values.items():
                setattr(kept, k, v)
    db.flush()
    if rows:
        db.execute(delete(IgdbRelated).where(IgdbRelated.igdb_id.in_(list(rows))))
        links = [
            {"igdb_id": igdb_id, "kind": kind, "other_id": other}
            for igdb_id, row in rows.items()
            for kind, other in related(row)
        ]
        if links:
            db.execute(insert(IgdbRelated), links)
        db.execute(delete(IgdbImage).where(IgdbImage.igdb_id.in_(list(rows))))
        images: dict[str, dict] = {}
        for igdb_id, row in rows.items():
            cover = _cover(row)
            if cover:
                images.setdefault(cover, {"image_id": cover, "igdb_id": igdb_id, "kind": "cover"})
            for shot in detail(row)["screenshots"]:
                images.setdefault(shot, {"image_id": shot, "igdb_id": igdb_id, "kind": "screenshot"})
        # An image another game already holds stays with that game.
        if images:
            taken = set(db.scalars(select(IgdbImage.image_id).where(IgdbImage.image_id.in_(list(images)))))
            fresh = [v for k, v in images.items() if k not in taken]
            if fresh:
                db.execute(insert(IgdbImage), fresh)
    db.execute(delete(IgdbMatch).where(IgdbMatch.console_id == console.id))
    if found:
        db.execute(
            insert(IgdbMatch),
            [
                {"game_id": gid, "console_id": console.id, "igdb_id": row["id"], "how": how}
                for gid, (row, how) in found.items()
                if isinstance(row.get("id"), int)
            ],
        )
    console.igdb_platforms = ",".join(str(p) for p in platform_ids) or None
    db.flush()
    facts.for_consoles(db, [console])


def _drop_unused(db: Session) -> None:
    used = select(IgdbMatch.igdb_id)
    db.execute(delete(IgdbGame).where(IgdbGame.id.not_in(used)))


def run(run_id: int | None = None, *, session_factory: Callable[[], Session] = SessionLocal) -> int:
    """Read IGDB for every console with games. Returns the LoadRun id."""
    with session_factory() as db:
        row = db.get(LoadRun, run_id) if run_id else None
        if row is None:
            row = LoadRun(source=SOURCE)
            db.add(row)
            db.commit()
        problems: list[str] = []

        def stage(text: str) -> None:
            log.info("IGDB: %s", text)
            row.stage = text
            db.commit()

        try:
            if not configured():
                raise source.Refused(NOT_SET)
            with source.Igdb() as igdb:
                stage("Signing in to Twitch")
                igdb.check()
                extras = _usable_extras(igdb, problems)
                fields = ",".join([FIELDS, *extras])

                stage("Asking IGDB for its consoles")
                known: dict[int, dict] = {}
                for page in igdb.every("platforms", "name,alternative_name"):
                    known.update({p["id"]: p for p in page if isinstance(p.get("id"), int)})

                with_games = {cid for (cid,) in db.execute(select(Game.console_id).distinct())}
                consoles = [
                    c for c in db.scalars(select(Console).order_by(Console.name)) if c.id in with_games
                ]
                totals = {"consoles": 0, "games": 0, "matched": 0, "near": 0, "igdb_games": 0}
                per_console = []
                for n, c in enumerate(consoles, 1):
                    ids = platforms_for(c.slug, known)
                    if not ids:
                        problems.append(
                            f"{c.name}: IGDB has no console by that name, so its games have no details."
                        )
                        continue
                    stage(f"Reading {c.name}, {n} of {len(consoles)}")
                    where = f"platforms = ({','.join(str(i) for i in ids)})"
                    try:
                        rows = [r for page in igdb.every("games", fields, where) for r in page]
                    except net.SourceError as e:
                        problems.append(f"Couldn't read {c.name}: {e}. Its earlier details are kept.")
                        continue
                    games = list(db.scalars(select(Game).where(Game.console_id == c.id)))
                    found = match(games, rows, ids, launch_days.first_day(c))
                    save_console(db, c, found, ids)
                    db.commit()
                    listed = [g for g in games if g.listed]
                    missing = [g.title for g in listed if g.id not in found]
                    matched = len(listed) - len(missing)
                    near = sum(1 for g in listed if g.id in found and found[g.id][1] == NEAR)
                    totals["consoles"] += 1
                    totals["games"] += len(listed)
                    totals["matched"] += matched
                    totals["near"] += near
                    per_console.append(
                        {
                            "name": c.name,
                            "games": len(listed),
                            "matched": matched,
                            "near": near,
                            "platforms": [known[i].get("name") or str(i) for i in ids],
                        }
                    )
                    if missing:
                        problems.append(_unmatched_line(c.name, missing, len(listed)))

                stage("Tidying up")
                _drop_unused(db)
                db.commit()
                totals["igdb_games"] = db.query(IgdbGame).count()

            row.counts = json.dumps(
                {
                    **totals,
                    "match_version": MATCH_VERSION,
                    "detail_version": DETAIL_VERSION,
                    "per_console": per_console,
                }
            )
            row.ok = True
            row.stage = "Done"
        except (source.Refused, source.BadQuery, net.SourceError) as e:
            db.rollback()
            row = db.get(LoadRun, row.id)
            row.ok, row.stage = False, "Stopped"
            row.error = str(e)[:1000]
            log.warning("IGDB reading stopped: %s", row.error)
        except Exception as e:  # keep the run row honest; the log has the details
            db.rollback()
            row = db.get(LoadRun, row.id)
            row.ok, row.stage = False, "Stopped"
            row.error = f"Unexpected error: {type(e).__name__}"
            log.exception("IGDB reading failed")
        finally:
            row.problems = "\n".join(problems)[:20_000] or None
            row.finished_at = utcnow()
            db.commit()
            if row.ok:
                log.info(
                    "IGDB read: %s", {k: v for k, v in json.loads(row.counts).items() if k != "per_console"}
                )
        return row.id


# ---- pictures ----

PICTURES_KEY = "igdb.pictures"
# The sizes pages use, and the kind of picture each is for.
SIZES = {
    "cover_small": "cover",
    "cover_big": "cover",
    "screenshot_med": "screenshot",
    "screenshot_big": "screenshot",
}
IMAGE_RE = re.compile(r"^[a-z0-9]{1,40}$")
_stats_lock = threading.Lock()
_stats: tuple[float, dict] | None = None
# The saved pictures stop growing past this: the ones saved longest ago are
# deleted (down to nine tenths of it), and fetched again if asked for.
CACHE_LIMIT = 4 * 1024**3
# One download of a picture at a time (others asking wait, then use it).
_download_locks = [threading.Lock() for _ in range(64)]
_saved_lock = threading.Lock()
_saved_bytes: int | None = None  # counted once, then kept up as pictures are saved
# A .part file this old is left from a download that stopped.
PART_AGE = 3600


def pictures_on(db: Session) -> bool:
    """On unless switched off on Settings > Game data."""
    row = db.get(Setting, PICTURES_KEY)
    return row is None or row.value == "on"


def set_pictures(db: Session, on: bool) -> None:
    row = db.get(Setting, PICTURES_KEY)
    if row is None:
        db.add(Setting(key=PICTURES_KEY, value="on" if on else "off"))
    else:
        row.value = "on" if on else "off"
    db.commit()


def picture_link(size: str, image_id: str | None) -> str | None:
    return urlbase.link(f"/api/pictures/igdb/{size}/{image_id}.jpg") if image_id else None


def igdb_link(url) -> str | None:
    """The game's page on IGDB: only an address on www.igdb.com."""
    return url[:500] if isinstance(url, str) and url.startswith("https://www.igdb.com/") else None


def cache_dir() -> Path:
    return picture_dir() / "igdb"


def cached_picture(db: Session, size: str, image_id: str) -> Path | None:
    """The saved file for one IGDB picture, downloading it the first time.
    None when pictures are off, or for a size or image this site doesn't use."""
    kind = SIZES.get(size)
    if kind is None or not IMAGE_RE.match(image_id or "") or not pictures_on(db):
        return None
    known = db.get(IgdbImage, image_id)
    if known is None or known.kind != kind:
        return None
    path = cache_dir() / size / f"{known.image_id}.jpg"
    if path.is_file():
        return path
    with _download_locks[hash((size, known.image_id)) % len(_download_locks)]:
        if path.is_file():  # saved by the request that asked first
            return path
        data = source.download_picture(size, known.image_id)
        part = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.part")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(data)
            os.replace(part, path)
        except OSError as e:
            part.unlink(missing_ok=True)
            log.warning("An IGDB picture couldn't be saved: %s", e.strerror or type(e).__name__)
            return None
    _forget_stats()
    _count_saved(len(data), path)
    return path


def _files() -> list[tuple[float, int, Path]]:
    """Every saved picture (when saved, bytes, path); stale .part files go."""
    out = []
    folder = cache_dir()
    if not folder.is_dir():
        return out
    now = time.time()
    for sub in folder.iterdir():
        if not sub.is_dir():
            continue
        with os.scandir(sub) as entries:
            for e in entries:
                if not e.is_file():
                    continue
                st = e.stat()
                if e.name.endswith(".jpg"):
                    out.append((st.st_mtime, st.st_size, Path(e.path)))
                elif e.name.endswith(".part") and now - st.st_mtime > PART_AGE:
                    Path(e.path).unlink(missing_ok=True)
    return out


def _count_saved(added: int, keep: Path) -> None:
    """Keep the saved pictures under CACHE_LIMIT, deleting the ones saved
    longest ago (never ``keep``, the one just saved)."""
    global _saved_bytes
    with _saved_lock:
        if _saved_bytes is None:
            files = _files()
            _saved_bytes = sum(size for _, size, _ in files)
        else:
            files = None
            _saved_bytes += added
        if _saved_bytes <= CACHE_LIMIT:
            return
        if files is None:
            files = _files()
            _saved_bytes = sum(size for _, size, _ in files)
        target = CACHE_LIMIT * 9 // 10
        dropped = 0
        for _, size, path in sorted(files, key=lambda f: f[0]):
            if _saved_bytes <= target:
                break
            if path == keep:
                continue
            try:
                path.unlink()
            except OSError:
                continue
            _saved_bytes -= size
            dropped += 1
    if dropped:
        log.info(
            "Deleted %d of the oldest saved IGDB pictures to stay under %d GB.",
            dropped,
            CACHE_LIMIT // 1024**3,
        )
        _forget_stats()


def _forget_stats() -> None:
    global _stats
    with _stats_lock:
        _stats = None


def cache_stats() -> dict:
    """How many IGDB pictures are saved here, and their size (kept a minute)."""
    global _stats
    with _stats_lock:
        if _stats is not None and time.monotonic() - _stats[0] < 60:
            return _stats[1]
    files = size = 0
    folder = cache_dir()
    if folder.is_dir():
        for sub in folder.iterdir():
            if not sub.is_dir():
                continue
            with os.scandir(sub) as entries:
                for e in entries:
                    if e.is_file() and e.name.endswith(".jpg"):
                        files += 1
                        size += e.stat().st_size
    out = {"files": files, "bytes": size}
    with _stats_lock:
        _stats = (time.monotonic(), out)
    return out


def empty_cache() -> dict:
    """Delete every saved IGDB picture. Returns what was there."""
    global _saved_bytes
    before = cache_stats()
    with _saved_lock:
        shutil.rmtree(cache_dir(), ignore_errors=True)
        _saved_bytes = None
    _forget_stats()
    return before
