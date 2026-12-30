"""For the phone app: what it keeps so "Do we already own this?" works in a
shop without a connection, and how marks made there come back.

GET  /api/catalog/compact   every game in a few fields, plus the consoles
GET  /api/server/games      what's on the server (Arcadarr's library)
GET  /api/games/{id}        where a game's page is, from its id
GET  /api/me/marks          this person's marks, or those changed since a time
POST /api/me/marks/sync     marks made on the phone, each with when it was made

All with a sign-in or an API key (X-Api-Key). The two big lists carry an ETag:
send it back as If-None-Match and the answer is a short 304 until the list
changes. They come compressed for a client that accepts gzip; they hold no
secrets and nothing a visitor typed, which is why these two may be (main.py
leaves other API answers alone).

A sync keeps whichever change was made last, game by game: the phone's when
it was made after the person's last change here, the server's otherwise, and
the answer lists the phone's changes that lost. A time ahead of the server's
clock counts as now, so a phone with a wrong clock can't win every time.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import threading
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import Console, Game, LoadRun, Mark, MarkRemoval, ServerGame, User, utcnow
from ..services import games as game_lists
from ..services import marking
from ..words import tr
from .bounds import IdField, IdPath

router = APIRouter(tags=["phone"])

# A phone asking what changed since its last answer is given changes from a
# minute before then too, so one saved while that answer was being read
# isn't missed. Seeing a change twice does no harm.
OVERLAP = timedelta(minutes=1)
# Changes in one sync. More go in the next.
MAX_CHANGES = 100
# The two big lists: kept until they change, asked again each time.
CACHE = "private, no-cache"

_lock = threading.Lock()
_compact: dict = {}


def _stamp(value: datetime | None) -> str | None:
    value = marking.utc(value)
    return value.isoformat() if value else None


def _accepts_gzip(request: Request) -> bool:
    for part in request.headers.get("accept-encoding", "").lower().split(","):
        name, _, params = part.strip().partition(";")
        if name.strip() in ("gzip", "*"):
            q = params.strip()
            return not (q.startswith("q=") and q[2:].strip() in ("0", "0.0", "0.00", "0.000"))
    return False


def _matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    tags = [t.strip().removeprefix("W/") for t in header.split(",")]
    return etag in tags or "*" in tags


def _send(request: Request, raw: bytes, etag: str, packed: bytes | None = None) -> Response:
    headers = {"ETag": etag, "Cache-Control": CACHE, "Vary": "Accept-Encoding"}
    if _matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    if _accepts_gzip(request):
        headers["Content-Encoding"] = "gzip"
        return Response(packed or gzip.compress(raw, 6), media_type="application/json", headers=headers)
    return Response(raw, media_type="application/json", headers=headers)


def _pack(data: dict) -> tuple[bytes, str]:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return raw, '"' + hashlib.sha256(raw).hexdigest()[:32] + '"'


def _catalog_stamp(db: Session) -> tuple:
    """Changes whenever the games could have: a game added, or a reading of
    the lists finished (which is what changes names and what's listed)."""
    count, last = db.execute(select(func.count(Game.id), func.max(Game.id))).one()
    run = db.scalar(
        select(func.max(LoadRun.id)).where(
            LoadRun.source == game_lists.SOURCE, LoadRun.finished_at.is_not(None)
        )
    )
    consoles = db.scalar(select(func.count(Console.id)))
    return (str(db.get_bind().url), count, last, run, consoles)


def _build_compact(db: Session) -> dict:
    consoles = db.execute(
        select(Console.id, Console.slug, Console.name, Console.short_name).order_by(Console.id)
    ).all()
    rows = db.execute(
        select(
            Game.id,
            Game.console_id,
            Game.title,
            Game.variant,
            Game.in_na,
            Game.in_eu,
            Game.in_jp,
            Game.title_na,
            Game.title_eu,
            Game.title_jp,
        )
        .where(Game.listed.is_(True), Game.unlicensed.is_(False))
        .order_by(Game.id)
    ).all()
    games = []
    for gid, cid, title, variant, na, eu, jp, t_na, t_eu, t_jp in rows:
        regions = [r for r, here in (("na", na), ("eu", eu), ("jp", jp)) if here]
        others = sorted({t for t in (t_na, t_eu, t_jp) if t and t != title}) or None
        games.append([gid, cid, title, variant, regions, others])
    return {
        "made": utcnow().isoformat(),
        "fields": ["id", "console_id", "title", "variant", "regions", "other_titles"],
        "consoles": [[cid, slug, name, short] for cid, slug, name, short in consoles],
        "games": games,
    }


@router.get(
    "/catalog/compact",
    responses={200: {"description": "The games and consoles, or 304 when the ETag sent still fits"}},
)
def catalog_compact(request: Request, _: User = Depends(current_user), db: Session = Depends(get_session)):
    """Every game a search can find, as ``[id, console_id, title, variant,
    regions, other_titles]`` (regions from "na", "eu", "jp"; other_titles the
    names it has elsewhere, or null), and the consoles as ``[id, slug, name,
    short_name]``. About 560 KB compressed for the whole catalog."""
    stamp = _catalog_stamp(db)
    with _lock:
        if _compact.get("stamp") != stamp:
            raw, etag = _pack(_build_compact(db))
            _compact.update(stamp=stamp, raw=raw, etag=etag, packed=gzip.compress(raw, 6))
        raw, etag, packed = _compact["raw"], _compact["etag"], _compact["packed"]
    return _send(request, raw, etag, packed)


@router.get(
    "/server/games",
    responses={200: {"description": "The server's games, or 304 when the ETag sent still fits"}},
)
def server_games(request: Request, _: User = Depends(current_user), db: Session = Depends(get_session)):
    """What's on the server, read from Arcadarr every hour: ``[game_id,
    status]``, status "owned" (it has the files) or "wanted" (Arcadarr is
    looking for it)."""
    rows = db.execute(select(ServerGame.game_id, ServerGame.status).order_by(ServerGame.game_id)).all()
    raw, etag = _pack({"games": [[gid, status] for gid, status in rows]})
    return _send(request, raw, etag)


@router.get("/games/{game_id}")
def game_by_id(game_id: IdPath, _: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    """Where a game from the compact list lives: its console's slug and its
    own, which its page and the mark buttons use."""
    found = db.execute(
        select(Game, Console).join(Console, Console.id == Game.console_id).where(Game.id == game_id)
    ).first()
    if found is None:
        raise HTTPException(status_code=404, detail=tr("No such game."))
    g, c = found
    return {
        "id": g.id,
        "console": c.slug,
        "slug": g.slug,
        "title": g.title,
        "variant": g.variant,
        "path": f"/consoles/{c.slug}/games/{g.slug}",
    }


def _mark_out(m: Mark) -> dict:
    return {
        "game_id": m.game_id,
        "mark": m.status,
        "form": m.form,
        "changed_at": _stamp(m.changed_at or m.created_at),
    }


@router.get("/me/marks")
def my_marks(
    since: datetime | None = Query(
        None, description="The `next` of the last answer: only what changed since"
    ),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """This person's marks: all of them, or with ``since`` only those changed
    since then, plus the games whose mark was taken off. Keep ``next`` and
    send it as ``since`` next time."""
    now = utcnow()
    marks = select(Mark).where(Mark.user_id == user.id)
    removed = select(MarkRemoval).where(
        MarkRemoval.user_id == user.id,
        MarkRemoval.game_id.not_in(select(Mark.game_id).where(Mark.user_id == user.id)),
    )
    if since is not None:
        since = marking.utc(since)
        marks = marks.where(func.coalesce(Mark.saved_at, Mark.created_at) > since)
        removed = removed.where(MarkRemoval.saved_at > since)
    return {
        "next": (now - OVERLAP).isoformat(),
        "marks": [_mark_out(m) for m in db.scalars(marks.order_by(Mark.game_id))],
        "removed": (
            [{"game_id": r.game_id, "removed_at": _stamp(r.removed_at)} for r in db.scalars(removed)]
            if since is not None
            else []
        ),
    }


class MarkChange(BaseModel):
    game_id: IdField
    mark: Literal["own", "want"] | None
    form: Literal["shelf", "file"] | None = None
    at: datetime = Field(description="When the person made it, with its time zone (UTC when left out)")


class SyncIn(BaseModel):
    changes: Annotated[list[MarkChange], Field(max_length=MAX_CHANGES)]


@router.post("/me/marks/sync")
def sync_marks(body: SyncIn, user: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    """Marks made on the phone. For each game the last change made wins.
    ``lost`` gives the server's mark for each change that lost (mark null
    when it was taken off here); ``unknown`` the game ids this server
    doesn't have."""
    latest: dict[int, MarkChange] = {}
    for change in sorted(body.changes, key=lambda c: marking.utc(c.at)):
        latest[change.game_id] = change
    found = {
        g.id: (g, c)
        for g, c in db.execute(
            select(Game, Console).join(Console, Console.id == Game.console_id).where(Game.id.in_(latest))
        ).all()
    }
    saved = same = 0
    lost: list[dict] = []
    unknown: list[int] = []
    # Once Requestarr can't be reached, the rest of the wants here are only
    # noted (asked the next time), not each made to wait for it.
    reachable = True
    for game_id, change in latest.items():
        if game_id not in found:
            unknown.append(game_id)
            continue
        g, c = found[game_id]
        row = db.scalar(select(Mark).where(Mark.user_id == user.id, Mark.game_id == game_id))
        removal = db.get(MarkRemoval, (user.id, game_id)) if row is None else None
        form = change.form if change.mark == "own" else None
        now_here = (row.status, row.form) if row is not None else (None, None)
        if now_here == (change.mark, form):
            same += 1
            continue
        here = marking.last_change(row, removal)
        at = min(marking.utc(change.at), utcnow())
        if here is not None and at <= here:
            lost.append(
                _mark_out(row)
                if row
                else {"game_id": game_id, "mark": None, "form": None, "changed_at": _stamp(here)}
            )
            continue
        marking.apply(db, user, g, c, change.mark, form, at=at)
        db.commit()
        reachable = marking.send_later(db, user, ask=reachable)
        saved += 1
    return {"saved": saved, "same": same, "lost": lost, "unknown": unknown}
