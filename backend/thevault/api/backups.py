"""Settings > Backups, for admins: list, make, download, delete, upload and
restore backups (services/backups.py).

An API key may list, make and download backups, so a script can keep
copies elsewhere; uploading and restoring need a signed-in admin.
"""

from __future__ import annotations

import logging
import shutil

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..auth import require_admin, require_signed_in_admin
from ..models import User
from ..services import backups, events, runner
from ..words import tr

log = logging.getLogger(__name__)

router = APIRouter(prefix="/backups", tags=["backups"])

KEEP_PRIVATE = "Backups contain your keys and password hashes: keep them private."


def _overview() -> dict:
    return {
        "backups": backups.list_all(),
        "daily": backups.daily_on(),
        "keep": backups.keep(),
        "next_daily": (n.isoformat() if (n := backups.next_daily_shown()) else None),
        "problem": backups.problem(),
        "folder": str(backups.folder()),
        "kinds": {kind: tr(label) for kind, label in backups.KINDS.items()},
        "warning": KEEP_PRIVATE,
    }


@router.get("")
def list_backups(_: User = Depends(require_admin)) -> dict:
    return _overview()


@router.post("", status_code=201)
def back_up_now(admin: User = Depends(require_admin)) -> dict:
    made = backups.make("manual")
    events.note("backup.make", by=admin, target=made.get("name"))
    log.info("Backup made by profile %s", admin.id)
    return made


@router.get("/{name}")
def download_backup(name: str, admin: User = Depends(require_admin)) -> FileResponse:
    path = backups.path_of(name)
    if path is None:
        raise HTTPException(status_code=404, detail=tr("No such backup."))
    # A backup holds every saved key and password hash: who took one is kept.
    events.note("backup.download", by=admin, target=path.name)
    # Reviewed: backups.path_of picks the file from the backups folder's own listing,
    # so the name from the request never builds this path.
    # codeql[py/path-injection]
    return FileResponse(path, media_type="application/zip", filename=path.name)


@router.delete("/{name}", status_code=204)
def delete_backup(name: str, admin: User = Depends(require_signed_in_admin)) -> None:
    if not backups.delete(name):
        raise HTTPException(status_code=404, detail=tr("No such backup."))
    events.note("backup.delete", by=admin, target=name)


# The file's own limit (backups.MAX_UPLOAD) answers first, in its own words.
@router.post("/upload", status_code=201, max_body_size=backups.MAX_UPLOAD + 1024 * 1024)
async def upload_backup(request: Request, admin: User = Depends(require_signed_in_admin)) -> dict:
    """The file itself is the request body (Content-Type application/zip).
    It goes to disk as it comes, never whole into memory."""
    work = await run_in_threadpool(backups.upload_folder)
    part = work / "upload.zip"
    size = 0
    try:
        with open(part, "wb") as f:
            pending = bytearray()
            async for chunk in request.stream():
                size += len(chunk)
                if size > backups.MAX_UPLOAD:
                    raise HTTPException(status_code=413, detail=tr("That file is too big to be a backup."))
                pending += chunk
                if len(pending) >= 4 * 1024 * 1024:
                    await run_in_threadpool(f.write, bytes(pending))
                    pending.clear()
            if pending:
                await run_in_threadpool(f.write, bytes(pending))
        if not size:
            raise HTTPException(status_code=400, detail=tr("Choose a backup file first."))
    except BaseException:
        await run_in_threadpool(shutil.rmtree, work, True)
        raise
    try:
        saved = await run_in_threadpool(backups.save_upload, part)
    except backups.BackupError as e:
        raise HTTPException(status_code=400, detail=tr(str(e))) from e
    await run_in_threadpool(events.note, "backup.upload", by=admin, target=saved.get("name"))
    return saved


class RestoreBody(BaseModel):
    # The page asks first; the API wants the same yes.
    confirm: bool = False


@router.post("/{name}/restore")
def restore_backup(name: str, body: RestoreBody, admin: User = Depends(require_signed_in_admin)) -> dict:
    if not body.confirm:
        raise HTTPException(status_code=400, detail=tr("Confirm the restore first."))
    try:
        done = backups.restore(name)
    except backups.BackupError as e:
        raise HTTPException(status_code=400, detail=tr(str(e))) from e
    except runner.Busy as e:
        raise HTTPException(
            status_code=409, detail=tr("A data reading is running. Try again when it has finished.")
        ) from e
    events.note("backup.restore", by=admin, target=name)
    log.warning("Restore of %s asked by profile %s", name, admin.id)
    return done
