"""Do we already own this? A search for someone in a shop with a cartridge in
their hand: for each game found, whether it's on their shelf, whether it's on
the server, its versions, and whether someone here wants it.

Anyone signed in. "On your shelf" is the person's own "I own this" that says
the cartridge or disc; an own that says "a file", or doesn't say, is told
apart and never counted as the shelf. "On the server" is Arcadarr's library,
always on a line of its own. Others' "I want this": an admin sees who, anyone
else only that someone here does (each profile's marks are private).

Games are found as in Search (api/search.py), and nothing here asks
Requestarr: a search runs as the person types.
"""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import MARK_WANT, Console, Game, GameVersion, Mark, User
from .marks import ownership
from .search import MIN_LENGTH, game_search

router = APIRouter(tags=["own"])

LIMIT = 20
# Versions listed on a card; the rest are counted.
VERSIONS_SHOWN = 6


def _versions(db: Session, game_ids: list[int]) -> dict[int, list[GameVersion]]:
    out: dict[int, list[GameVersion]] = defaultdict(list)
    if game_ids:
        for v in db.scalars(
            select(GameVersion).where(GameVersion.game_id.in_(game_ids)).order_by(GameVersion.id)
        ):
            out[v.game_id].append(v)
    return out


def _others_wanting(db: Session, user: User, game_ids: list[int]) -> dict[int, list[str]]:
    """Who else here wants each game: active profiles only, never this person."""
    out: dict[int, list[str]] = defaultdict(list)
    if game_ids:
        rows = db.execute(
            select(Mark.game_id, User.display_name, User.username)
            .join(User, User.id == Mark.user_id)
            .where(
                Mark.game_id.in_(game_ids),
                Mark.status == MARK_WANT,
                Mark.user_id != user.id,
                User.is_active.is_(True),
            )
            .order_by(func.lower(func.coalesce(User.display_name, User.username)))
        ).all()
        for game_id, display, username in rows:
            out[game_id].append(display or username)
    return out


@router.get("/own")
def own_check(
    q: str = Query(..., max_length=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """The games whose names match ``q``, closest first, each with where this
    person has it and whether someone else here wants it."""
    text = " ".join(q.split())
    if len(text) < MIN_LENGTH:
        return {"q": text, "games": [], "games_total": 0}
    where, closeness = game_search(text)
    total = db.scalar(select(func.count(Game.id)).where(*where)) or 0
    rows = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .where(*where)
        .order_by(closeness, Game.sort_title, Console.generation, Console.name)
        .limit(LIMIT)
    ).all()
    ids = [g.id for g, _ in rows]
    marks = ownership(db, user, ids)
    versions = _versions(db, ids)
    wanting = _others_wanting(db, user, ids)
    games = []
    for g, c in rows:
        vs = versions.get(g.id, [])
        names = wanting.get(g.id, [])
        games.append(
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
                "regions": [r for r in ("na", "eu", "jp") if getattr(g, f"in_{r}")],
                **marks[g.id],
                "versions": [
                    {
                        "regions": v.regions.split(",") if v.regions else [],
                        "revision": v.revision,
                        "serial": v.serial,
                        "discs": v.discs,
                    }
                    for v in vs[:VERSIONS_SHOWN]
                ],
                "versions_total": len(vs),
                # Someone else here wants it; who, for an admin only.
                "others_want": bool(names),
                "wanted_by": names if user.is_admin else None,
            }
        )
    return {
        "q": text,
        "games": games,
        "games_total": total,
        "server_games_mine": user.counts_server_games,
    }
