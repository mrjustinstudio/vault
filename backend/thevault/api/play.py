"""What should we play? (services/picking.py has the rules.)

GET /api/play           the games that match, best score first, a page at a time
GET /api/play/pick      one of them at random ("Pick for me"), leaving out the
                        ones already shown (`seen`)
GET /api/play/choices   the genres to choose from, with how many games each has
GET /api/play/people    who can be picked with ("Who's playing")

Anyone signed in. The person's own marks and play status are read, and with
`with` (picking together) those of the people named, each of whom must have
turned on "Others here can pick games with you" on My account. That is asked
again on every request, so turning it off counts at once, for a pick someone
already has open too. Anyone else, admins included, is answered as if no such
person existed. With models.PICKER_NEEDS_OWN_SWITCH, the person picking must
have it on too (403 otherwise).
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..auth import current_user
from ..db import get_session
from ..models import MARK_OWN, Mark, User
from ..services import picking
from ..words import tr
from .bounds import DB_MAX, Offset
from .covers import pictures_for
from .marks import ownership

router = APIRouter(tags=["play"])

MAX_PAGE = 100

Players = Literal["any", "one", "two", "four"]
Have = Literal["ours", "server", "mine", "all"]
Mood = Literal["relaxed", "scary", "funny", "quick", "story", "brainy"]


# At most this many others pick together with one person.
MAX_WITH = 10
PersonId = Annotated[int, Field(ge=1, le=DB_MAX)]


def _together(
    with_: list[PersonId] = Query(
        default_factory=list,
        alias="with",
        max_length=MAX_WITH,
        description="People picking with you: their ids from /api/play/people",
    ),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> list[int]:
    """The people picking with this person. Anyone who hasn't turned picking
    together on (or is switched off, or gone) gets the same answer as an id
    nobody has, so the answer never tells who exists or who said no."""
    others = [p for p in dict.fromkeys(with_) if p != user.id]
    if others and models.PICKER_NEEDS_OWN_SWITCH and not user.picks_together:
        raise HTTPException(
            status_code=403,
            detail=tr("Turn on picking games together on My account first, to pick with others."),
        )
    for person_id in others:
        person = db.get(User, person_id)
        if person is None or not person.is_active or not person.picks_together:
            raise HTTPException(status_code=404, detail=tr("No such person to pick with."))
    return others


def _ask(
    others: list[int] = Depends(_together),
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
        others=others,
    )


def _games(db: Session, user: User, rows, others: list[int]) -> list[dict]:
    """The games as the page shows them. `owned` and the other marks are this
    person's own; `theirs` says one of the others picking with them owns it."""
    ids = [g.id for g, _, _, _ in rows]
    marks = ownership(db, user, ids)
    theirs = set()
    if others and ids:
        theirs = set(
            db.scalars(
                select(Mark.game_id).where(
                    Mark.user_id.in_(others), Mark.game_id.in_(ids), Mark.status == MARK_OWN
                )
            )
        )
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
                "theirs": g.id in theirs,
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
        "games": _games(db, user, rows, ask.others),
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
        "game": _games(db, user, [row], ask.others)[0] if row else None,
    }


@router.get("/play/choices")
def choices(
    have: Have = "ours",
    others: list[int] = Depends(_together),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """The genres there are among the games to pick from, most games first,
    and the moods."""
    return {
        "genres": [{"name": n, "games": c} for n, c in picking.genre_counts(db, user, have, others)],
        "moods": list(picking.MOODS),
    }


@router.get("/play/people")
def people(user: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    """Who's playing: the other people here who turned on picking together,
    and whether this person has. Nobody else is listed, for admins too."""
    others = db.scalars(select(User).where(User.id != user.id, User.is_active.is_(True))).all()
    shown = sorted(
        ({"id": u.id, "name": u.display_name or u.username} for u in others if u.picks_together),
        key=lambda p: p["name"].casefold(),
    )
    return {
        "pick_together": user.picks_together,
        "own_switch_needed": models.PICKER_NEEDS_OWN_SWITCH,
        "people": shown,
    }
