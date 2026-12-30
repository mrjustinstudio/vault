"""The facts the game filters ask about, worked out from IGDB's details.

IGDB's details for each matched game are kept as JSON (igdb_games.data), which
a filter can't query quickly. This puts the parts filters need into two plain
tables: game_facts (year, release days, scores, players) and game_tags (genres,
themes and game modes). Each game here gets its own row, with the dates and
player counts IGDB gives for its console's platforms.

What IGDB doesn't say stays empty and is never taken as "no": a game with no
game modes is neither one-player nor multiplayer, so a filter for either leaves
it out and the page says how many it couldn't judge.

The tables are rebuilt for a console each time IGDB is read for it, and in full
when the way they are worked out changes (FACTS_VERSION), at start.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import UTC, datetime

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..models import Console, Game, GameFacts, GameTag, IgdbGame, IgdbMatch, Setting

log = logging.getLogger(__name__)

# Bump when anything below changes what ends up in the tables: the next start
# rebuilds them all.
# 2: developers and series as tags too, for the suggestions.
FACTS_VERSION = 2
VERSION_KEY = "facts_version"

SINGLE = "Single player"
# IGDB game modes that mean more than one person plays.
MULTI = frozenset(
    {"Multiplayer", "Co-operative", "Split screen", "Massively Multiplayer Online (MMO)", "Battle Royale"}
)
COOP = "Co-operative"
# IGDB writes a release known to the day as "Jun 11, 2004"; "1994",
# "Mar 1994", "Q2 1994" and "TBD" aren't.
_TO_THE_DAY = re.compile(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$")
_REGIONS = ("na", "eu", "jp")
TAG_LENGTH = 64


def _platforms(console: Console) -> set[int]:
    out = set()
    for part in (console.igdb_platforms or "").split(","):
        if part.strip().isdigit():
            out.add(int(part))
    return out


def _day(release: dict) -> str | None:
    when = release.get("when")
    if (
        not isinstance(when, int)
        or isinstance(when, bool)
        or not _TO_THE_DAY.match(release.get("date") or "")
    ):
        return None
    try:
        return datetime.fromtimestamp(when, UTC).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _year(release: dict) -> int | None:
    when = release.get("when")
    if not isinstance(when, int) or isinstance(when, bool):
        return None
    try:
        return datetime.fromtimestamp(when, UTC).year
    except (OverflowError, OSError, ValueError):
        return None


def _count(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _score(scores: dict, which: str) -> tuple[int | None, int | None]:
    s = scores.get(which) if isinstance(scores, dict) else None
    if not isinstance(s, dict):
        return None, None
    score, count = s.get("score"), _count(s.get("count"))
    if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100 or not count:
        return None, None
    return score, count


def work_out(data: dict, platforms: set[int]) -> tuple[dict, list[tuple[str, str]]]:
    """The facts and tags of one game, from its IGDB details (igdb.detail's
    shape) and its console's IGDB platform ids."""
    here = [r for r in data.get("releases") or [] if isinstance(r, dict) and r.get("platform") in platforms]
    years = [y for y in map(_year, here) if y]
    year = min(years) if years else None
    if year is None and isinstance(data.get("first_release"), str) and data["first_release"][:4].isdigit():
        year = int(data["first_release"][:4])
    days = {"": None, **{r: None for r in _REGIONS}}
    for r in here:
        day = _day(r)
        if not day:
            continue
        region = r.get("region")
        for key in ("", *_REGIONS):
            if key == "" or region == key or region == "world":
                if days[key] is None or day < days[key]:
                    days[key] = day

    modes = [m for m in data.get("modes") or [] if isinstance(m, str)]
    known = bool(modes)
    single = (SINGLE in modes) if known else None
    multi = any(m in MULTI for m in modes) if known else None
    coop = (COOP in modes) if known else None
    # Exact counts in the same room, for this console's platforms (IGDB
    # gives some without a platform: those count for every console).
    local = coop_local = None
    for p in data.get("players") or []:
        if not isinstance(p, dict) or (p.get("platform") is not None and p.get("platform") not in platforms):
            continue
        most = max((_count(p.get(k)) or 0) for k in ("offlinemax", "offlinecoopmax"))
        if most:
            local = max(local or 0, most)
        together = _count(p.get("offlinecoopmax"))
        if together:
            coop_local = max(coop_local or 0, together)
    if local and local > 1:
        # A count of two or more says it's multiplayer, whatever the modes say.
        multi = True
    if coop_local and coop_local > 1:
        coop = True

    critic, critic_n = _score(data.get("scores") or {}, "critics")
    user, user_n = _score(data.get("scores") or {}, "players")
    facts = {
        "year": year,
        "released": days[""],
        "released_na": days["na"],
        "released_eu": days["eu"],
        "released_jp": days["jp"],
        "critic_score": critic,
        "critic_count": critic_n,
        "user_score": user,
        "user_count": user_n,
        "single": single,
        "multiplayer": multi,
        "coop": coop,
        "max_players": local,
        "coop_players": coop_local,
    }
    tags: list[tuple[str, str]] = []
    for kind, key in (
        ("genre", "genres"),
        ("theme", "themes"),
        ("mode", "modes"),
        ("dev", "developers"),
        ("series", "series"),
    ):
        for name in data.get(key) or []:
            if isinstance(name, str) and name.strip() and (kind, name.strip()[:TAG_LENGTH]) not in tags:
                tags.append((kind, name.strip()[:TAG_LENGTH]))
    return facts, tags


def for_consoles(db: Session, consoles: list[Console]) -> int:
    """Replace the facts and tags of these consoles' games from their IGDB
    matches. Returns how many games got facts. Doesn't commit."""
    total = 0
    for console in consoles:
        game_ids = select(Game.id).where(Game.console_id == console.id)
        db.execute(delete(GameTag).where(GameTag.game_id.in_(game_ids)))
        db.execute(delete(GameFacts).where(GameFacts.console_id == console.id))
        platforms = _platforms(console)
        rows = db.execute(
            select(IgdbMatch.game_id, IgdbMatch.igdb_id, IgdbGame.data)
            .join(IgdbGame, IgdbGame.id == IgdbMatch.igdb_id)
            .where(IgdbMatch.console_id == console.id)
        ).all()
        facts, tags = [], []
        for game_id, igdb_id, data in rows:
            try:
                parsed = json.loads(data or "{}")
            except ValueError:
                parsed = {}
            if not isinstance(parsed, dict):
                parsed = {}
            f, t = work_out(parsed, platforms)
            facts.append({"game_id": game_id, "console_id": console.id, "igdb_id": igdb_id, **f})
            tags.extend({"game_id": game_id, "kind": k, "name": n} for k, n in t)
        if facts:
            db.execute(insert(GameFacts), facts)
        if tags:
            db.execute(insert(GameTag), tags)
        total += len(facts)
    return total


def rebuild(db: Session) -> int:
    """Every console's facts, and the version they were made with. Commits."""
    started = time.monotonic()
    count = for_consoles(db, list(db.scalars(select(Console))))
    row = db.get(Setting, VERSION_KEY)
    if row is None:
        db.add(Setting(key=VERSION_KEY, value=str(FACTS_VERSION)))
    else:
        row.value = str(FACTS_VERSION)
    db.commit()
    log.info("Filters: worked out facts for %s games in %.1f s", count, time.monotonic() - started)
    return count


def stale(db: Session) -> bool:
    row = db.get(Setting, VERSION_KEY)
    return row is None or row.value != str(FACTS_VERSION)


def ensure(db: Session) -> bool:
    """Rebuild when the facts were made another way, or never. Returns
    whether it did."""
    if not stale(db):
        return False
    rebuild(db)
    return True
