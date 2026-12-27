"""Each person's own marks: "I own this" and "I want this", their lists, and
whether Arcadarr's library counts as theirs.

A game counts as owned by someone when they marked it so, or when it is on
the server and their profile counts the server's games as theirs (the
admin's does unless they turn it off). Marks are private to each profile.

"I want this" also asks Requestarr for the game when Requestarr is set up
(services/requesting.py); un-ticking it takes back a request still waiting.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import MARK_OWN, MARK_WANT, SERVER_OWNED, Console, Game, Mark, ServerGame, User
from ..services import requesting
from .common import user_out

router = APIRouter(tags=["marks"])

MAX_PAGE = 200


def owned_clause(user: User):
    """SQL: the game counts as this person's."""
    marked = exists().where(Mark.user_id == user.id, Mark.game_id == Game.id, Mark.status == MARK_OWN)
    if not user.counts_server_games:
        return marked
    on_server = exists().where(ServerGame.game_id == Game.id, ServerGame.status == SERVER_OWNED)
    return or_(marked, on_server)


def wanted_clause(user: User):
    """SQL: this person wants it and doesn't have it."""
    marked = exists().where(Mark.user_id == user.id, Mark.game_id == Game.id, Mark.status == MARK_WANT)
    return marked & ~owned_clause(user)


def _request_out(m: Mark | None) -> dict | None:
    if m is None or m.status != MARK_WANT or not (m.request_status or m.request_note):
        return None
    return {"status": m.request_status, "note": m.request_note}


def ownership(db: Session, user: User, game_ids: list[int], refresh: bool = False) -> dict[int, dict]:
    """For each game: this person's mark, the server's status, what that
    adds up to (owned / wanted), and how a request for it stands. With
    ``refresh``, request statuses are brought up to date from Requestarr."""
    if not game_ids:
        return {}
    rows = {
        m.game_id: m
        for m in db.scalars(select(Mark).where(Mark.user_id == user.id, Mark.game_id.in_(game_ids)))
    }
    if refresh and requesting.refresh(user, [m for m in rows.values() if m.status == MARK_WANT]):
        db.commit()
    marks = {gid: m.status for gid, m in rows.items()}
    server = dict(
        db.execute(
            select(ServerGame.game_id, ServerGame.status).where(ServerGame.game_id.in_(game_ids))
        ).all()
    )
    out = {}
    for gid in game_ids:
        mark, status = marks.get(gid), server.get(gid)
        owned = mark == MARK_OWN or (status == SERVER_OWNED and user.counts_server_games)
        out[gid] = {
            "mark": mark,
            "server": status,
            "owned": owned,
            "wanted": mark == MARK_WANT and not owned,
            "request": _request_out(rows.get(gid)),
        }
    return out


class MarkIn(BaseModel):
    mark: Literal["own", "want"] | None


@router.put("/consoles/{slug}/games/{game_slug}/mark")
def set_mark(
    slug: str,
    game_slug: str,
    body: MarkIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    found = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .where(Console.slug == slug, Game.slug == game_slug)
    ).first()
    if found is None:
        raise HTTPException(status_code=404, detail="No such game.")
    g, c = found
    row = db.scalar(select(Mark).where(Mark.user_id == user.id, Mark.game_id == g.id))
    if row is not None and row.status == MARK_WANT and body.mark != MARK_WANT:
        requesting.cancel(user, row)
        row.request_id = row.request_status = row.request_note = None
    if body.mark is None:
        if row is not None:
            db.delete(row)
            row = None
    elif row is None:
        row = Mark(user_id=user.id, game_id=g.id, status=body.mark)
        db.add(row)
    else:
        row.status = body.mark
    # Ask Requestarr once; a press after a failed try asks again.
    if row is not None and row.status == MARK_WANT and row.request_id is None and requesting.configured():
        requesting.ask(db, user, row, g, c)
    db.commit()
    return ownership(db, user, [g.id])[g.id]


@router.get("/me/games")
def my_games(
    which: Literal["own", "want"] = Query("own", alias="list"),
    console: str | None = Query(None, max_length=64),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=MAX_PAGE),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """The games this person owns or wants, console by console."""
    clause = owned_clause(user) if which == MARK_OWN else wanted_clause(user)
    per_console = db.execute(
        select(Console.slug, Console.name, Console.short_name, func.count(Game.id))
        .join(Game, Game.console_id == Console.id)
        .where(clause)
        .group_by(Console.id)
        .order_by(Console.released.is_(None), Console.released, Console.name)
    ).all()
    where = [clause]
    if console:
        where.append(Console.slug == console)
    total = (
        db.scalar(select(func.count(Game.id)).join(Console, Console.id == Game.console_id).where(*where)) or 0
    )
    rows = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .where(*where)
        .order_by(Console.released.is_(None), Console.released, Console.name, Game.sort_title, Game.id)
        .offset(offset)
        .limit(limit)
    ).all()
    marks = ownership(db, user, [g.id for g, _ in rows], refresh=which == MARK_WANT)
    return {
        "list": which,
        "console": console,
        "total": total,
        "offset": offset,
        "limit": limit,
        "server_games_mine": user.counts_server_games,
        "consoles": [{"slug": s, "name": n, "short_name": sn, "count": c} for s, n, sn, c in per_console],
        "games": [
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
                "regions": [r for r in ("na", "eu", "jp") if getattr(g, f"in_{r}")],
                **marks[g.id],
            }
            for g, c in rows
        ],
    }


class ServerGamesIn(BaseModel):
    mine: bool


@router.put("/me/server-games")
def set_server_games(
    body: ServerGamesIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """Count Arcadarr's library as this person's own games, or not."""
    user = db.get(User, user.id)
    user.server_games_mine = body.mine
    db.commit()
    return user_out(user)
