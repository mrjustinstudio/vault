"""Health check, version, and the System pages (admins only): Status, the
menu's count, the new-version check with every release's notes, Logs, and
Restart (the account menu)."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import __version__, logbuffer
from ..auth import current_user, require_admin, require_signed_in_admin
from ..db import get_session
from ..models import Event, User
from ..services import diagnostics as diagnostics_service
from ..services import events, runner, updates
from ..services import status as status_service
from ..words import tr
from .bounds import DB_MAX

router = APIRouter(prefix="/system", tags=["system"])
log = logging.getLogger(__name__)
# How long after answering a restart the process stops, so the answer gets out.
RESTART_DELAY = 0.5


@router.get("/health")
def health() -> JSONResponse:
    """Open to everyone, for Docker and Synology health checks: overall ok
    or not (status 503) and the version, nothing else."""
    result = status_service.health()
    return JSONResponse(result, status_code=200 if result["ok"] else 503)


@router.get("/status")
def status(_: User = Depends(current_user)) -> dict:
    """The version, and an id that changes each time The Vault starts."""
    return {"app": "The Vault", "version": __version__, "boot": status_service.BOOT}


@router.get("/overview")
def overview(_: User = Depends(require_admin)) -> dict:
    """Settings > Status: version, sizes, the last backup, the last and next
    readings, and every check."""
    return status_service.overview()


@router.get("/diagnostics")
def diagnostics(_: User = Depends(require_admin)) -> dict:
    """System > Status's "Copy diagnostics": a plain-text report for a problem
    report, with names, addresses, keys and file paths left out."""
    return {"text": diagnostics_service.report()}


@router.get("/badge")
def badge(_: User = Depends(require_admin)) -> dict:
    """The count on the menu's System link: checks that need a look, plus one
    when a new version is out. Light enough for every page load."""
    return status_service.badge()


@router.get("/updates")
def update_history(_: User = Depends(require_admin)) -> dict:
    """System > Updates: every full release with its notes, and which one
    this server runs (when checking for new versions is on)."""
    return updates.history()


@router.get("/update")
def update(_: User = Depends(require_admin)) -> dict:
    """Whether a newer release is out (checked once a day when allowed)."""
    return updates.status()


@router.post("/update/check")
def check_update_now(_: User = Depends(require_signed_in_admin)) -> dict:
    """Check for a new release now (the setting must allow it)."""
    if not updates.enabled():
        raise HTTPException(status_code=400, detail=tr("Checking for new versions is turned off."))
    updates.check()
    return updates.status()


@router.get("/logs")
def get_logs(
    _: User = Depends(require_admin),
    level: str | None = Query(None, description="Minimum level: DEBUG, INFO, WARNING, ERROR"),
    q: str | None = Query(None, max_length=200, description="Text to look for"),
    before_id: int | None = Query(None, ge=1, le=DB_MAX, description="Only lines older than this id"),
    limit: int = Query(200, ge=1, le=1000),
) -> dict:
    if level and not logbuffer.level_number(level):
        raise HTTPException(status_code=400, detail=tr("Unknown level {level}", level=repr(level)))
    entries = logbuffer.buffer.query(level=level, q=q, before_id=before_id, limit=limit)
    return {
        "entries": entries,
        "has_more": len(entries) == limit,
        "kept": len(logbuffer.buffer),
        "capacity": logbuffer.MAX_RECORDS,
        "counts": logbuffer.buffer.counts(),
        "files_on": logbuffer.log_dir() is not None,
    }


@router.get("/events")
def list_events(
    before: int | None = Query(None, ge=1, le=DB_MAX),
    area: str | None = Query(None, pattern=r"^[a-z]{2,20}$"),
    limit: int = Query(50, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_session),
) -> dict:
    """System > Events, newest first, a page at a time (``before`` is the
    last id of the page before). ``area`` keeps one kind, such as "user"."""
    q = select(Event).order_by(Event.id.desc())
    if before:
        q = q.where(Event.id < before)
    if area:
        q = q.where(Event.action.startswith(f"{area}.", autoescape=True))
    rows = db.scalars(q.limit(limit + 1)).all()
    return {
        "events": [
            {
                "id": r.id,
                "at": (r.at if r.at.tzinfo else r.at.replace(tzinfo=UTC)).isoformat(),
                "who": r.who,
                "action": r.action,
                "target": r.target,
            }
            for r in rows[:limit]
        ],
        "more": len(rows) > limit,
        "kept_days": events.KEEP_DAYS,
    }


@router.delete("/logs")
def clear_logs(admin: User = Depends(require_admin)) -> dict:
    """Empty the on-screen list. Log files are kept."""
    cleared = logbuffer.buffer.clear()
    events.note("logs.clear", by=admin)
    return {"cleared": cleared}


@router.get("/logs/files")
def get_log_files(_: User = Depends(require_admin)) -> dict:
    d = logbuffer.log_dir()
    return {"folder": str(d) if d else None, "files": logbuffer.list_files()}


@router.get("/logs/files/{name}")
def download_log_file(name: str, _: User = Depends(require_admin)) -> FileResponse:
    p = logbuffer.file_path(name)
    if p is None:
        raise HTTPException(status_code=404, detail=tr("No such log file"))
    # Reviewed: logbuffer.file_path only returns vault.log files in the log folder.
    # codeql[py/path-injection]
    return FileResponse(p, media_type="text/plain; charset=utf-8", filename=name)


def _stop_process() -> None:
    """Stop the way Docker's ``docker stop`` does. uvicorn finishes the
    requests in hand and exits, and the container's restart policy
    (``restart: unless-stopped``) starts The Vault again. The tests replace
    this."""
    os.kill(os.getpid(), signal.SIGTERM)


@router.post("/restart", status_code=202)
async def restart(admin: User = Depends(require_signed_in_admin)) -> dict:
    """Restart The Vault (the account menu, admins only). Refused while a data
    reading or a restore is running, so neither is cut off half way."""
    try:
        runner.close_for_restart()
    except runner.Busy:
        raise HTTPException(
            status_code=409, detail=tr("A data reading is running. Try again when it has finished.")
        ) from None
    await run_in_threadpool(events.note, "system.restart", by=admin)
    log.warning("Restarting: asked for by %s", admin.username)
    asyncio.get_running_loop().call_later(RESTART_DELAY, _stop_process)
    # The page waits for a different boot id from /system/status: then the
    # new process is the one answering.
    return {"restarting": True, "boot": status_service.BOOT}
