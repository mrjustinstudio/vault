"""Bring my games from another app, and take my list away.

1. GET  /me/import/example.csv: the example file.
2. POST /me/import/preview: the file as the request body (a CSV file, a
   LaunchBox platform file, or a zip of LaunchBox's Data\\Platforms folder);
   says what each row matched. Nothing is saved.
   POST /me/import/romm: the same, read from the person's RomM with the
   address and a read-only token they give (used once, never kept). Admins
   only, since the server visits the address given.
3. POST /me/import/save: the games the person confirmed, as JSON. A backup
   is made first; the marks go on this person's own profile only.
4. GET  /me/export.csv: this person's list in the same CSV, which step 2
   reads back.
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import connections
from ..auth import current_user, require_admin
from ..db import get_session
from ..models import RATING_MAX, Mark, Play, User
from ..services import backups, events, importing, marking
from ..words import tr
from .bounds import IdField

log = logging.getLogger(__name__)
router = APIRouter(prefix="/me", tags=["me"])


def _csv(text: str, filename: str) -> Response:
    # A BOM so spreadsheets open accented names right; the import skips it.
    return Response(
        content="\ufeff" + text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get("/import/example.csv")
def example_file(_: User = Depends(current_user)) -> Response:
    """A small example of the CSV the import reads."""
    return _csv(importing.to_csv(importing.EXAMPLE), "the-vault-example.csv")


@router.get("/export.csv")
def export_my_list(user: User = Depends(current_user), db: Session = Depends(get_session)) -> Response:
    """This person's owned and wanted games and play status, as CSV."""
    day = datetime.now(UTC).date().isoformat()
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in user.username).strip("-") or "profile"
    log.info("Profile %s exported its list", user.id)
    return _csv(importing.to_csv(importing.export_rows(db, user)), f"the-vault-{safe}-{day}.csv")


# One import is read at a time on the whole server, so many big files at
# once can't use up its memory; and only a few are being sent at once.
_reading = threading.Lock()
_receiving = threading.BoundedSemaphore(3)


@contextmanager
def _one_at_a_time():
    if not _reading.acquire(blocking=False):
        raise HTTPException(
            status_code=409, detail=tr("Another list is being read right now. Try again in a minute.")
        )
    try:
        yield
    finally:
        _reading.release()


def _preview(db: Session, user: User, data: bytes) -> dict:
    return _preview_rows(db, user, importing.read_any(data))


def _preview_rows(db: Session, user: User, rows: list[importing.Row]) -> dict:
    importing.match(db, rows)
    ids = {i for r in rows for i in r.game_ids}
    games = importing.game_info(db, ids)
    # All of this person's, read once: no IN (...) as long as the file.
    marks = dict(db.execute(select(Mark.game_id, Mark.status).where(Mark.user_id == user.id)).all())
    plays = dict(db.execute(select(Play.game_id, Play.status).where(Play.user_id == user.id)).all())
    counts = {"matched": 0, "choose": 0, "not_found": 0, "skipped": 0}
    out = []
    for r in rows:
        counts[r.state] += 1
        out.append(
            {
                "line": r.line,
                "platform": r.platform,
                "name": r.name,
                "variant": r.variant or None,
                "mark": r.mark,
                "form": r.form,
                "play": r.play,
                "said": r.said,
                "started_on": r.started_on,
                "finished_on": r.finished_on,
                "rating": r.rating,
                "state": r.state,
                "reason": r.reason,
                "games": r.game_ids,
            }
        )
    for gid, info in games.items():
        info["mine"] = {"mark": marks.get(gid), "play": plays.get(gid)}
    return {"rows": out, "counts": counts, "games": {str(k): v for k, v in games.items()}}


# The file's own limit (importing.UPLOAD_MAX_BYTES) answers first, in its own words.
@router.post(
    "/import/preview",
    max_body_size=importing.UPLOAD_MAX_BYTES + 1024 * 1024,
    openapi_extra={
        "requestBody": {"required": True, "content": {"text/csv": {"schema": {"type": "string"}}}}
    },
)
async def preview_import(
    request: Request, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """The CSV file itself is the request body. Says which game each row
    is, which rows fit several (the person chooses) and which fit none."""
    if not _receiving.acquire(blocking=False):
        raise HTTPException(
            status_code=409, detail=tr("Another list is being read right now. Try again in a minute.")
        )
    try:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > importing.UPLOAD_MAX_BYTES:
                raise HTTPException(status_code=413, detail=tr("That file is too big to be a game list."))
            data += chunk
    finally:
        _receiving.release()
    if not data:
        raise HTTPException(status_code=400, detail=tr("Choose a CSV file first."))
    # Taken only once the file is here, so a slow upload holds up no reading.
    with _one_at_a_time():
        try:
            return await run_in_threadpool(_preview, db, user, data)
        except importing.TooBig as e:
            raise HTTPException(status_code=413, detail=tr(str(e))) from e
        except importing.ListError as e:
            raise HTTPException(status_code=400, detail=tr(str(e))) from e


class RommIn(BaseModel):
    address: str = Field(min_length=1, max_length=300)
    token: str = Field(min_length=1, max_length=300)


@router.post("/import/romm")
def preview_romm(
    body: RommIn, user: User = Depends(require_admin), db: Session = Depends(get_session)
) -> dict:
    """Reads every game in the person's RomM (GET /api/roms, their own
    status and rating with each) and says what each matched, like a file.
    The token is used for this reading only: never saved or written to the
    logs. Nothing is saved here. Admins only: the server goes to whatever
    address is given, and its answers would let anyone map the home
    network from inside."""
    address = body.address.strip()
    token = body.token.strip()
    if not connections.URL_RE.match(address):
        raise HTTPException(
            status_code=422, detail=tr("The address should look like http://192.168.1.10:8080.")
        )
    if connections.metadata_address(address):
        raise HTTPException(status_code=422, detail=tr(connections.METADATA_ADDRESS))
    if not connections.KEY_RE.match(token):
        raise HTTPException(
            status_code=422, detail=tr("That doesn't look like a token. Paste it again, without spaces.")
        )
    with _one_at_a_time():
        try:
            rows = importing.read_romm(address, token)
        except importing.ListError as e:
            raise HTTPException(status_code=400, detail=tr(str(e))) from e
    log.info("Profile %s read its RomM for an import (%s games)", user.id, len(rows))
    return _preview_rows(db, user, rows)


class ImportItem(BaseModel):
    game_id: IdField
    mark: Literal["own", "want"] | None = None
    # For "own": the cartridge or disc, or a file; null when the file doesn't say.
    form: Literal["shelf", "file"] | None = None
    play: Literal["playing", "finished", "backlog", "dropped", "played"] | None = None
    started_on: date | None = None
    finished_on: date | None = None
    rating: int | None = Field(default=None, ge=0, le=RATING_MAX)


class ImportIn(BaseModel):
    items: list[ImportItem] = Field(max_length=importing.MAX_ROWS)


# A whole list (importing.MAX_ROWS games) is about 7 MB.
SAVE_MAX_BYTES = 16 * 1024 * 1024


@router.post("/import/save", max_body_size=SAVE_MAX_BYTES)
def save_import(
    body: ImportIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """Add the confirmed games to this person's marks and play status. A
    backup of the whole database is made first. Wants aren't sent to
    Requestarr: nothing starts by itself."""
    items = [i for i in body.items if i.mark or i.play or i.rating is not None]
    if not items:
        raise HTTPException(status_code=400, detail=tr("There's nothing to add."))
    # Not while a restore puts another database in place (it waits for us too).
    if not backups.RESTORE_LOCK.acquire(blocking=False):
        raise HTTPException(
            status_code=409, detail=tr("A restore is running. Try again when it has finished.")
        )
    try:
        # One from this person's import a few minutes ago was made before
        # this one too, so it's kept and used again.
        made = backups.recent_before_import(user.id)
        if made is None:
            try:
                made = backups.make("before-import", by=user.id)
            except Exception as e:  # a full disk, or a folder that can't be written
                log.warning("Backup before an import failed: %s", e)
                raise HTTPException(
                    status_code=503,
                    detail=tr("A backup couldn't be made first, so nothing was added. Try again later."),
                ) from e
            backups.prune_before_import()
        counts = importing.save(
            db,
            user,
            [
                importing.Item(i.game_id, i.mark, i.play, i.started_on, i.finished_on, i.form, i.rating)
                for i in items
            ],
        )
    finally:
        backups.RESTORE_LOCK.release()
    # Requests taken back (a want now owned), once the import is saved.
    marking.send_later(db, user)
    events.note("account.import", by=user, target=str(counts["saved"]))
    log.info("Profile %s imported %s games (%s new)", user.id, len(items), counts["saved"])
    return {**counts, "backup": made.get("name")}
