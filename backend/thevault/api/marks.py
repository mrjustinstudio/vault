"""Each person's own marks: "I own this" and "I want this", their lists, and
whether Arcadarr's library counts as theirs.

A game counts as owned by someone when they marked it so, or when it is on
the server and their profile counts the server's games as theirs (the
admin's does unless they turn it off). Marks are private to each profile.

An "own" mark can say how: the cartridge or disc ("shelf") or a file. A
game on the server is a third thing again: having the file doesn't mean
having the cartridge someone is holding in a shop.

"I want this" also asks Requestarr for the game when Requestarr is set up
(services/requesting.py); un-ticking it takes back a request still waiting.

Apart from those, each person can say where they are with a game (playing,
finished, backlog, dropped or just played) and the days they started and
finished it, and rate it 0 to 100. A rated game counts as played: rating one
with no status marks it Played, and it keeps a status while it has a rating.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from ..auth import current_user
from ..db import get_session
from ..models import (
    MARK_OWN,
    MARK_WANT,
    RATING_MAX,
    SERVER_OWNED,
    Console,
    Game,
    Mark,
    Play,
    ServerGame,
    User,
)
from ..services import marking, requesting
from ..words import tr
from .bounds import Offset
from .common import user_out
from .covers import pictures_for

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


PlayStatus = Literal["playing", "finished", "backlog", "dropped", "played"]
MyList = Literal["own", "want", "playing", "finished", "backlog", "dropped", "played", "rated"]


def play_clause(user: User, status: str):
    """SQL: this person's play status for the game is ``status``."""
    return exists().where(Play.user_id == user.id, Play.game_id == Game.id, Play.status == status)


def rated_clause(user: User):
    """SQL: this person rated the game."""
    return exists().where(Play.user_id == user.id, Play.game_id == Game.id, Play.rating.is_not(None))


def _play_out(p: Play | None) -> dict | None:
    if p is None:
        return None
    return {
        "status": p.status,
        "started_on": p.started_on.isoformat() if p.started_on else None,
        "finished_on": p.finished_on.isoformat() if p.finished_on else None,
        "rating": p.rating,
    }


def _request_out(m: Mark | None) -> dict | None:
    if m is None or m.status != MARK_WANT or not (m.request_status or m.request_note):
        return None
    # Notes are kept in the words of the language they were made in; older
    # English ones are put into the reader's language when they match.
    return {"status": m.request_status, "note": tr(m.request_note) if m.request_note else None}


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
    plays = {
        p.game_id: p
        for p in db.scalars(select(Play).where(Play.user_id == user.id, Play.game_id.in_(game_ids)))
    }
    server = dict(
        db.execute(
            select(ServerGame.game_id, ServerGame.status).where(ServerGame.game_id.in_(game_ids))
        ).all()
    )
    out = {}
    for gid in game_ids:
        row, status = rows.get(gid), server.get(gid)
        mark = row.status if row else None
        owned = mark == MARK_OWN or (status == SERVER_OWNED and user.counts_server_games)
        out[gid] = {
            # The game's id, as in the phone's game list and marks sync.
            "id": gid,
            "mark": mark,
            # How they have it, for "own": "shelf", "file" or null (not said).
            "form": row.form if row and mark == MARK_OWN else None,
            "server": status,
            "owned": owned,
            "wanted": mark == MARK_WANT and not owned,
            "request": _request_out(rows.get(gid)),
            "play": _play_out(plays.get(gid)),
        }
    return out


def house_rating(db: Session, game_id: int) -> dict | None:
    """The game's rating across everyone here who shares theirs: the
    average, and how many people it is from. None when nobody shared one."""
    avg, n = db.execute(
        select(func.avg(Play.rating), func.count(Play.id))
        .join(User, User.id == Play.user_id)
        .where(
            Play.game_id == game_id,
            Play.rating.is_not(None),
            User.share_ratings.is_(True),
            User.is_active.is_(True),
        )
    ).one()
    if not n:
        return None
    return {"rating": round(avg), "people": n}


class MarkIn(BaseModel):
    mark: Literal["own", "want"] | None
    # For "own": the cartridge or disc, or a file. Left out, an "own" that
    # stays "own" keeps what it said; null says nothing.
    form: Literal["shelf", "file"] | None = None


def _game(db: Session, slug: str, game_slug: str) -> tuple[Game, Console]:
    found = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .where(Console.slug == slug, Game.slug == game_slug)
    ).first()
    if found is None:
        raise HTTPException(status_code=404, detail=tr("No such game."))
    return found[0], found[1]


@router.put("/consoles/{slug}/games/{game_slug}/mark")
def set_mark(
    slug: str,
    game_slug: str,
    body: MarkIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    g, c = _game(db, slug, game_slug)
    marking.apply(db, user, g, c, body.mark, body.form if "form" in body.model_fields_set else marking.KEEP)
    db.commit()
    marking.send_later(db, user)
    return ownership(db, user, [g.id])[g.id]


# The earliest day a start or finish can be: before any home console.
FIRST_DAY = date(1950, 1, 1)


class PlayIn(BaseModel):
    status: PlayStatus | None
    started_on: date | None = None
    finished_on: date | None = None


@router.put("/consoles/{slug}/games/{game_slug}/play")
def set_play(
    slug: str,
    game_slug: str,
    body: PlayIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """Set where this person is with the game, or clear it (status null).
    The whole state is sent each time: status and both days."""
    g, _ = _game(db, slug, game_slug)
    # A day ahead allows for time zones east of the server.
    last_day = date.today() + timedelta(days=1)
    for day in (body.started_on, body.finished_on):
        if day is not None and not FIRST_DAY <= day <= last_day:
            raise HTTPException(status_code=422, detail=tr("Pick a day between 1950 and today."))
    if body.started_on and body.finished_on and body.finished_on < body.started_on:
        raise HTTPException(status_code=422, detail=tr("The finish day can't be before the start day."))
    row = db.scalar(select(Play).where(Play.user_id == user.id, Play.game_id == g.id))
    if body.status is None and row is not None and row.rating is not None:
        # A rated game was played: it stays Played until the rating goes.
        row.status = "played"
        row.started_on = row.finished_on = None
    elif body.status is None:
        if row is not None:
            db.delete(row)
    else:
        if row is None:
            row = Play(user_id=user.id, game_id=g.id)
            db.add(row)
        row.status = body.status
        row.started_on = body.started_on
        row.finished_on = body.finished_on
    db.commit()
    return ownership(db, user, [g.id])[g.id]


class RatingIn(BaseModel):
    # 0 to 100; null takes the rating away (no rating is not a zero).
    rating: int | None = Field(ge=0, le=RATING_MAX)


@router.put("/consoles/{slug}/games/{game_slug}/rating")
def set_rating(
    slug: str,
    game_slug: str,
    body: RatingIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """Rate the game 0 to 100, or take the rating away. Rating a game with
    no play status marks it Played; taking the rating away keeps the status."""
    g, _ = _game(db, slug, game_slug)
    row = db.scalar(select(Play).where(Play.user_id == user.id, Play.game_id == g.id))
    if body.rating is not None:
        if row is None:
            row = Play(user_id=user.id, game_id=g.id, status="played")
            db.add(row)
        row.rating = body.rating
    elif row is not None:
        row.rating = None
    db.commit()
    return ownership(db, user, [g.id])[g.id]


@router.get("/me/games")
def my_games(
    which: MyList = Query("own", alias="list"),
    console: str | None = Query(None, max_length=64),
    offset: Offset = 0,
    limit: int = Query(100, ge=1, le=MAX_PAGE),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """The games this person owns, wants, has a play status on or rated,
    console by console; rated ones best first."""
    if which == MARK_OWN:
        clause = owned_clause(user)
    elif which == MARK_WANT:
        clause = wanted_clause(user)
    elif which == "rated":
        clause = rated_clause(user)
    else:
        clause = play_clause(user, which)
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
    query = select(Game, Console).join(Console, Console.id == Game.console_id).where(*where)
    if which == "rated":
        # Its own name for the table, so the rated clause's EXISTS keeps its own.
        mine = aliased(Play)
        query = query.join(mine, (mine.game_id == Game.id) & (mine.user_id == user.id)).order_by(
            mine.rating.desc(), Game.sort_title, Game.id
        )
    else:
        query = query.order_by(
            Console.released.is_(None), Console.released, Console.name, Game.sort_title, Game.id
        )
    rows = db.execute(query.offset(offset).limit(limit)).all()
    marks = ownership(db, user, [g.id for g, _ in rows], refresh=which == MARK_WANT)
    pictures = pictures_for(db, [g.id for g, _ in rows])
    return {
        "list": which,
        "console": console,
        "total": total,
        "offset": offset,
        "limit": limit,
        "server_games_mine": user.counts_server_games,
        # How many games are on each list, for the list buttons.
        "mark_counts": {
            MARK_OWN: db.scalar(select(func.count(Game.id)).where(owned_clause(user))) or 0,
            MARK_WANT: db.scalar(select(func.count(Game.id)).where(wanted_clause(user))) or 0,
        },
        "play_counts": dict(
            db.execute(
                select(Play.status, func.count(Play.id)).where(Play.user_id == user.id).group_by(Play.status)
            ).all()
        ),
        "rated_count": db.scalar(
            select(func.count(Play.id)).where(Play.user_id == user.id, Play.rating.is_not(None))
        )
        or 0,
        "consoles": [{"slug": s, "name": n, "short_name": sn, "count": c} for s, n, sn, c in per_console],
        "games": [
            {
                "slug": g.slug,
                "title": g.title,
                "variant": g.variant,
                "console": {"slug": c.slug, "name": c.name, "short_name": c.short_name},
                "regions": [r for r in ("na", "eu", "jp") if getattr(g, f"in_{r}")],
                **pictures[g.id],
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
