"""Cover pictures for game lists and pages, from IGDB, while pictures are on."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import IgdbGame, IgdbMatch
from ..services import igdb


def cover_ids(db: Session, game_ids: list[int]) -> dict[int, str]:
    """IGDB cover image ids for games that have one, while pictures are on."""
    if not game_ids or not igdb.pictures_on(db):
        return {}
    rows = db.execute(
        select(IgdbMatch.game_id, IgdbGame.cover)
        .join(IgdbGame, IgdbGame.id == IgdbMatch.igdb_id)
        .where(IgdbMatch.game_id.in_(game_ids), IgdbGame.cover.is_not(None))
    )
    return dict(rows.all())


def covers(db: Session, game_ids: list[int], size: str = "cover_small") -> dict[int, str]:
    """Cover links for games that have one, while pictures are on."""
    return {gid: igdb.picture_link(size, cover) for gid, cover in cover_ids(db, game_ids).items()}


def pictures_for(db: Session, game_ids: list[int]) -> dict[int, dict]:
    """For game lists: a small cover for list rows and a bigger one for the
    poster grid, or None for both."""
    ids = cover_ids(db, game_ids)
    return {
        gid: {
            "cover": igdb.picture_link("cover_small", ids.get(gid)),
            "poster": igdb.picture_link("cover_big", ids.get(gid)),
        }
        for gid in game_ids
    }
