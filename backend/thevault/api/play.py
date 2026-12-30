"""What should we play? (services/picking.py has the rules.)

GET /api/play           the games that match, best score first, a page at a time
GET /api/play/pick      one of them at random ("Pick for me"), leaving out the
                        ones already shown (`seen`)
GET /api/play/choices   the genres to choose from, with how many games each has

Anyone signed in. Only the person's own marks and play status are read.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import User
from ..services import picking
from .bounds import Offset
from .covers import pictures_for
from .marks import ownership

router = APIRouter(tags=["play"])

MAX_PAGE = 100

Players = Literal["any", "one", "two", "four"]
Have = Literal["ours", "server", "mine", "all"]
Mood = Literal["relaxed", "scary", "funny", "quick", "story", "brainy"]


def _ask(
    players: Players = "any",
    coop: bool = False,
    mood: Mood | None = None,
    genre: list[str] = Query(default_factory=list, max_length=10),
    console: list[str] = Query(default_factory=list, max_length=20),
    have: Have = "ours",
    finished: Literal["hide", "show"] = "hide",
) -> picking.Ask:
    return picking.Ask(
        players=players,
        coop=coop,
        mood=mood,
        genres=[g[:64] for g in genre if g.strip()],
        consoles=[c[:64] for c in console if c.strip()],
        have=have,
        hide_finished=finished == "hide",
    )


def _games(db: Session, user: User, rows) -> list[dict]:
    ids = [g.id for g, _, _, _ in rows]
    marks = ownership(db, user, ids)
    pictures = pictures_for(db, ids)
    tags = picking.tags_of(db, ids)
    out = []
    for g, c, f, score in rows:
        out.append(
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
                "year": f.year if f else None,
                "score": score,
                "single": f.single if f else None,
                "multiplayer": f.multiplayer if f else None,
                "coop": f.coop if f else None,
                "max_players": f.max_players if f else None,
                "genres": tags[g.id]["genre"],
                "themes": tags[g.id]["theme"],
                **pictures[g.id],
                **marks[g.id],
            }
        )
    return out


@router.get("/play")
def matches(
    ask: picking.Ask = Depends(_ask),
    offset: Offset = 0,
    limit: int = Query(50, ge=1, le=MAX_PAGE),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """The games that match, best score first. `unknown` says how many games
    the players or mood choice couldn't judge: IGDB doesn't say for them."""
    where, unknown = picking.base(db, user, ask)
    rows = db.execute(picking.best_first(where, offset, limit)).all()
    return {
        "total": picking.count_of(db, where),
        "offset": offset,
        "limit": limit,
        "unknown": unknown,
        "games": _games(db, user, rows),
    }


@router.get("/play/pick")
def pick(
    ask: picking.Ask = Depends(_ask),
    seen: list[str] = Query(default_factory=list, max_length=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """One matching game at random. `seen` is "console/game" of the ones
    already shown, so Another doesn't repeat them; when every match has been
    shown, it starts over."""
    where, unknown = picking.base(db, user, ask)
    leave_out = picking.ids_of(db, seen)
    row = db.execute(picking.one_at_random(where, leave_out)).first()
    again = False
    if row is None and leave_out:
        row, again = db.execute(picking.one_at_random(where, [])).first(), True
    return {
        "total": picking.count_of(db, where),
        "unknown": unknown,
        "again": again,
        "game": _games(db, user, [row])[0] if row else None,
    }


@router.get("/play/choices")
def choices(
    have: Have = "ours", user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """The genres there are among the games to pick from, most games first,
    and the moods."""
    return {
        "genres": [{"name": n, "games": c} for n, c in picking.genre_counts(db, user, have)],
        "moods": list(picking.MOODS),
    }
