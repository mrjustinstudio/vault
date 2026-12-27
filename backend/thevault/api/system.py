"""Health check, version, and the Logs page (admins only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from .. import __version__, logbuffer
from ..auth import current_user, require_admin
from ..models import User

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/health")
def health() -> dict:
    """Open to everyone, for Docker and Synology health checks."""
    return {"ok": True}


@router.get("/status")
def status(_: User = Depends(current_user)) -> dict:
    return {"app": "The Vault", "version": __version__}


@router.get("/logs")
def get_logs(
    _: User = Depends(require_admin),
    level: str | None = Query(None, description="Minimum level: DEBUG, INFO, WARNING, ERROR"),
    q: str | None = Query(None, max_length=200, description="Text to look for"),
    before_id: int | None = Query(None, ge=1, description="Only lines older than this id"),
    limit: int = Query(200, ge=1, le=1000),
) -> dict:
    if level and not logbuffer.level_number(level):
        raise HTTPException(status_code=400, detail=f"Unknown level {level!r}")
    entries = logbuffer.buffer.query(level=level, q=q, before_id=before_id, limit=limit)
    return {
        "entries": entries,
        "has_more": len(entries) == limit,
        "kept": len(logbuffer.buffer),
        "capacity": logbuffer.MAX_RECORDS,
        "counts": logbuffer.buffer.counts(),
        "files_on": logbuffer.log_dir() is not None,
    }


@router.delete("/logs")
def clear_logs(_: User = Depends(require_admin)) -> dict:
    """Empty the on-screen list. Log files are kept."""
    return {"cleared": logbuffer.buffer.clear()}


@router.get("/logs/files")
def get_log_files(_: User = Depends(require_admin)) -> dict:
    d = logbuffer.log_dir()
    return {"folder": str(d) if d else None, "files": logbuffer.list_files()}


@router.get("/logs/files/{name}")
def download_log_file(name: str, _: User = Depends(require_admin)) -> FileResponse:
    p = logbuffer.file_path(name)
    if p is None:
        raise HTTPException(status_code=404, detail="No such log file")
    # Reviewed: logbuffer.file_path only returns vault.log files in the log folder.
    # codeql[py/path-injection]
    return FileResponse(p, media_type="text/plain; charset=utf-8", filename=name)
