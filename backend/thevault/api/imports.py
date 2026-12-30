"""Bring my games from another app, and take my list away.

1. GET  /me/import/example.csv: the example file.
2. POST /me/import/preview: the CSV file as the request body; says what each
   row matched. Nothing is saved.
3. POST /me/import/save: the games the person confirmed, as JSON. A backup
   is made first; the marks go on this person's own profile only.
4. GET  /me/export.csv: this person's list in the same CSV, which step 2
   reads back.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import Mark, Play, User
from ..services import backups, events, importing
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


def _preview(db: Session, user: User, data: bytes) -> dict:
    rows = importing.read_rows(data)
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
                "state": r.state,
                "reason": r.reason,
                "games": r.game_ids,
            }
        )
    for gid, info in games.items():
        info["mine"] = {"mark": marks.get(gid), "play": plays.get(gid)}
    return {"rows": out, "counts": counts, "games": {str(k): v for k, v in games.items()}}


@router.post(
    "/import/preview",
    openapi_extra={
        "requestBody": {"required": True, "content": {"text/csv": {"schema": {"type": "string"}}}}
    },
)
async def preview_import(
    request: Request, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """The CSV file itself is the request body. Says which game each row
    is, which rows fit several (the person chooses) and which fit none."""
    chunks = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > importing.MAX_BYTES:
            raise HTTPException(status_code=413, detail=tr("That file is too big to be a game list."))
        chunks.append(chunk)
    if not size:
        raise HTTPException(status_code=400, detail=tr("Choose a CSV file first."))
    try:
        return await run_in_threadpool(_preview, db, user, b"".join(chunks))
    except importing.ListError as e:
        raise HTTPException(status_code=400, detail=tr(str(e))) from e


class ImportItem(BaseModel):
    game_id: IdField
    mark: Literal["own", "want"] | None = None
    # For "own": the cartridge or disc, or a file; null when the file doesn't say.
    form: Literal["shelf", "file"] | None = None
    play: Literal["playing", "finished", "backlog", "dropped"] | None = None
    started_on: date | None = None
    finished_on: date | None = None


class ImportIn(BaseModel):
    items: list[ImportItem] = Field(max_length=importing.MAX_ROWS)


@router.post("/import/save")
def save_import(
    body: ImportIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """Add the confirmed games to this person's marks and play status. A
    backup of the whole database is made first. Wants aren't sent to
    Requestarr: nothing starts by itself."""
    items = [i for i in body.items if i.mark or i.play]
    if not items:
        raise HTTPException(status_code=400, detail=tr("There's nothing to add."))
    # Not while a restore puts another database in place (it waits for us too).
    if not backups.RESTORE_LOCK.acquire(blocking=False):
        raise HTTPException(
            status_code=409, detail=tr("A restore is running. Try again when it has finished.")
        )
    try:
        try:
            made = backups.make("before-import")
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
            [importing.Item(i.game_id, i.mark, i.play, i.started_on, i.finished_on, i.form) for i in items],
        )
    finally:
        backups.RESTORE_LOCK.release()
    events.note("account.import", by=user, target=str(counts["saved"]))
    log.info("Profile %s imported %s games (%s new)", user.id, len(items), counts["saved"])
    return {**counts, "backup": made.get("name")}
