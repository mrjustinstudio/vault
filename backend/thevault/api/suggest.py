"""For you and Worth looking for (services/suggesting.py): suggestions made
here from the person's own ratings, each with the reason. With others
picking together (api/play.py's `with`), games that suit all of them."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import HIDE_NOT_FOR_ME, Console, Game, GameHide, User
from ..services import suggesting
from .bounds import Offset
from .covers import pictures_for
from .marks import ownership
from .play import _together

router = APIRouter(tags=["suggestions"])

MAX_PAGE = 50


def _console(c: Console) -> dict:
    return {"slug": c.slug, "name": c.name, "short_name": c.short_name}


@router.get("/suggestions")
def suggestions(
    kind: Literal["for_you", "worth"] = "for_you",
    offset: Offset = 0,
    limit: int = Query(24, ge=1, le=MAX_PAGE),
    others: list[int] = Depends(_together),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """For you (games someone here has, that you haven't played) or Worth
    looking for (games nobody here has), best first, each with why. Under
    five ratings, `enough` is false and the best-rated games come instead."""
    answer = suggesting.suggest(db, user, kind, others)
    page = answer.games[offset : offset + limit]
    ids = [g for g, _ in page]
    games = {g.id: g for g in db.scalars(select(Game).where(Game.id.in_(ids)))} if ids else {}
    consoles = {c.id: c for c in db.scalars(select(Console))}
    marks = ownership(db, user, ids)
    pictures = pictures_for(db, ids)
    me = answer.tastes[0]
    out = []
    for game_id, _ in page:
        g = games[game_id]
        why = suggesting.reason(db, answer.index, me, game_id) if answer.enough and me.enough else None
        if why:
            why["game"]["console"] = _console(consoles[why["game"]["console"]])
        elif not answer.enough:
            why = {"kind": "liked", "score": answer.index.quality.get(game_id)}
        else:
            # It suits the others; this person's own ratings say nothing against it.
            why = {"kind": "together"}
        out.append(
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "console": _console(consoles[g.console_id]),
                **pictures[game_id],
                **marks[game_id],
                "reason": why,
            }
        )
    people = {u.id: u.display_name or u.username for u in db.scalars(select(User).where(User.id.in_(others)))}
    return {
        "kind": kind,
        "enough": answer.enough,
        "rated": answer.rated,
        "needed": suggesting.ENOUGH,
        "total": len(answer.games),
        "offset": offset,
        "limit": limit,
        "with": [{"id": i, "name": people[i], "counted": i in answer.counted} for i in others if i in people],
        "set_aside": db.scalar(
            select(func.count()).where(GameHide.user_id == user.id, GameHide.kind == HIDE_NOT_FOR_ME)
        )
        or 0,
        "games": out,
    }


@router.delete("/suggestions/not-for-me")
def bring_back(user: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    """Bring back every game this person said was not for them."""
    gone = db.execute(delete(GameHide).where(GameHide.user_id == user.id, GameHide.kind == HIDE_NOT_FOR_ME))
    db.commit()
    return {"brought_back": gone.rowcount or 0}
