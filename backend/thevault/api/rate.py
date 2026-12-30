"""Rate games you know: well-known games from the consoles a person picks,
to rate a few quickly and get started. Games they rated or skipped ("I
haven't played it") don't come again; games they have a play status on come
first. Well known means many ratings on IGDB, then many versions in the
lists (for games IGDB doesn't know).

Also where a game is set aside: skipped here, or "Not for me" on the
suggestions. Both are private to each profile."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import case, delete, exists, func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import HIDE_SKIP, Console, Game, GameFacts, GameHide, GameVersion, Play, User
from .bounds import Offset
from .covers import pictures_for
from .marks import _game, owned_clause, ownership

router = APIRouter(tags=["ratings"])

PAGE = 20
# Consoles picked when the person hasn't picked any: the ones they have
# the most games on.
DEFAULT_CONSOLES = 3
MAX_CONSOLES = 20


def _picked(db: Session, user: User, consoles: str | None) -> list[Console]:
    if consoles:
        slugs = [s for s in dict.fromkeys(consoles.split(",")) if s][:MAX_CONSOLES]
        found = {c.slug: c for c in db.scalars(select(Console).where(Console.slug.in_(slugs)))}
        return [found[s] for s in slugs if s in found]
    mine = exists().where(Play.user_id == user.id, Play.game_id == Game.id)
    return list(
        db.scalars(
            select(Console)
            .join(Game, Game.console_id == Console.id)
            .where(owned_clause(user) | mine)
            .group_by(Console.id)
            .order_by(func.count(Game.id).desc(), Console.name)
            .limit(DEFAULT_CONSOLES)
        )
    )


@router.get("/rate/known")
def known_games(
    consoles: str | None = Query(None, max_length=1000),
    offset: Offset = 0,
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """Well-known games to rate from the consoles given (slugs, comma
    between), or from the consoles this person has the most games on.
    Leaves out games they rated or skipped."""
    picked = _picked(db, user, consoles)
    if not picked:
        return {"consoles": [], "games": [], "skipped": _skipped(db, user)}
    rated = exists().where(Play.user_id == user.id, Play.game_id == Game.id, Play.rating.is_not(None))
    skipped = exists().where(
        GameHide.user_id == user.id, GameHide.game_id == Game.id, GameHide.kind == HIDE_SKIP
    )
    played = exists().where(Play.user_id == user.id, Play.game_id == Game.id)
    versions = (
        select(func.count(GameVersion.id))
        .where(GameVersion.game_id == Game.id)
        .correlate(Game)
        .scalar_subquery()
    )
    known = func.coalesce(GameFacts.user_count, 0) + func.coalesce(GameFacts.critic_count, 0)
    rows = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .outerjoin(GameFacts, GameFacts.game_id == Game.id)
        .where(
            Game.console_id.in_([c.id for c in picked]),
            Game.listed.is_(True),
            Game.unlicensed.is_(False),
            ~rated,
            ~skipped,
        )
        .order_by(case((played, 0), else_=1), known.desc(), versions.desc(), Game.sort_title, Game.id)
        .offset(offset)
        .limit(PAGE)
    ).all()
    ids = [g.id for g, _ in rows]
    marks = ownership(db, user, ids)
    pictures = pictures_for(db, ids)
    return {
        "consoles": [{"slug": c.slug, "name": c.name, "short_name": c.short_name} for c in picked],
        "skipped": _skipped(db, user),
        "games": [
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
                **pictures[g.id],
                "play": marks[g.id]["play"],
            }
            for g, c in rows
        ],
    }


def _skipped(db: Session, user: User) -> int:
    return db.scalar(select(func.count()).where(GameHide.user_id == user.id, GameHide.kind == HIDE_SKIP)) or 0


class HideIn(BaseModel):
    kind: Literal["skip", "not_for_me"]
    on: bool = True


@router.put("/consoles/{slug}/games/{game_slug}/hide", status_code=204)
def set_hidden(
    slug: str,
    game_slug: str,
    body: HideIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> None:
    """Set the game aside for this person (skipped, or Not for me), or bring it back."""
    g, _ = _game(db, slug, game_slug)
    row = db.get(GameHide, (user.id, g.id, body.kind))
    if body.on and row is None:
        db.add(GameHide(user_id=user.id, game_id=g.id, kind=body.kind))
    elif not body.on and row is not None:
        db.delete(row)
    db.commit()


@router.delete("/rate/skipped")
def forget_skipped(user: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    """Bring back every game this person skipped on Rate games you know."""
    gone = db.execute(delete(GameHide).where(GameHide.user_id == user.id, GameHide.kind == HIDE_SKIP))
    db.commit()
    return {"brought_back": gone.rowcount or 0}
