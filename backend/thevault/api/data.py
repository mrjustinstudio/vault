"""Where the data stands, for admins: what each loader last did, what it
found, and a button to load or refresh now."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import (
    SERVER_OWNED,
    Company,
    Console,
    Game,
    GameVersion,
    IgdbMatch,
    LoadRun,
    Picture,
    Series,
    ServerGame,
    User,
)
from ..services import events, games, igdb, library, reference, requesting, runner
from ..sources import http as net
from ..words import tr

log = logging.getLogger(__name__)
router = APIRouter(prefix="/data", tags=["data"])

Source = Literal["reference", "games", "library", "igdb"]


class PicturesIn(BaseModel):
    on: bool


def _stamp(value: datetime | None) -> str | None:
    """SQLite hands back times without a zone; they are UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


def run_out(row: LoadRun | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "started_at": _stamp(row.started_at),
        "finished_at": _stamp(row.finished_at),
        "ok": row.ok,
        "stage": row.stage,
        "counts": json.loads(row.counts) if row.counts else None,
        "problems": row.problems.split("\n") if row.problems else [],
        "error": row.error,
    }


def _last(db: Session, source: str, ok_only: bool = False) -> LoadRun | None:
    q = select(LoadRun).where(LoadRun.source == source)
    if ok_only:
        q = q.where(LoadRun.ok.is_(True))
    return db.scalar(q.order_by(LoadRun.id.desc()).limit(1))


def _count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def _source_out(db: Session, source: str) -> dict:
    return {
        "running": runner.is_running(source),
        "last": run_out(_last(db, source)),
        "last_ok": run_out(_last(db, source, ok_only=True)),
    }


@router.get("/status")
def status(_: User = Depends(require_admin), db: Session = Depends(get_session)) -> dict:
    return {
        "reference": _source_out(db, reference.SOURCE),
        "games": {**_source_out(db, games.SOURCE), "lists_dir_set": games.lists_dir() is not None},
        "library": {**_source_out(db, library.SOURCE), "arcadarr_set": library.configured()},
        "igdb": {
            **_source_out(db, igdb.SOURCE),
            "igdb_set": igdb.configured(),
            "pictures": igdb.pictures_on(db),
            "cache": igdb.cache_stats(),
        },
        "requestarr_set": requesting.configured(),
        "totals": {
            "consoles": _count(db, Console),
            "companies": _count(db, Company),
            "series": _count(db, Series),
            "pictures": db.scalar(select(func.count()).select_from(Picture).where(Picture.path.is_not(None)))
            or 0,
            "games": db.scalar(select(func.count()).select_from(Game).where(Game.listed.is_(True))) or 0,
            "versions": _count(db, GameVersion),
            "with_details": _count(db, IgdbMatch),
            "on_server": db.scalar(
                select(func.count()).select_from(ServerGame).where(ServerGame.status == SERVER_OWNED)
            )
            or 0,
        },
        "refresh_days": runner.REFRESH_EVERY.days,
        "contact_set": net.contact() is not None,
    }


@router.post("/requestarr/check")
def check_requestarr(admin: User = Depends(require_admin)) -> dict:
    """Try Requestarr's address and service key, and whether it knows you."""
    try:
        version = requesting.ping()
    except requesting.Problem as e:
        # Reviewed: Problem holds The Vault's own words or Requestarr's short reply, never a traceback.
        # codeql[py/stack-trace-exposure]
        return {"ok": False, "detail": str(e)}
    said = (
        tr("Requestarr {version} answered and took the key.", version=version)
        + " "
        + requesting.profile_line(admin)
    )
    return {"ok": True, "detail": " ".join(said.split())}


@router.post("/{source}/refresh", status_code=202)
def refresh(source: Source, admin: User = Depends(require_admin), db: Session = Depends(get_session)) -> dict:
    if source == reference.SOURCE and net.contact() is None:
        raise HTTPException(status_code=409, detail=tr(reference.NO_CONTACT))
    if source == games.SOURCE and games.lists_dir() is None:
        raise HTTPException(status_code=409, detail=tr(games.NO_FOLDER))
    if source == library.SOURCE and not library.configured():
        raise HTTPException(status_code=409, detail=tr(library.NOT_SET))
    if source == igdb.SOURCE and not igdb.configured():
        raise HTTPException(status_code=409, detail=tr(igdb.NOT_SET))
    run_id = runner.start(source)
    if run_id is None:
        raise HTTPException(status_code=409, detail=tr("It's already running."))
    events.record(db, "data.refresh", by=admin, target=source)
    db.commit()
    log.info("%s data load started by profile %s", source.title(), admin.id)
    db.expire_all()
    return {"run": run_out(db.get(LoadRun, run_id))}


@router.put("/igdb/pictures")
def set_pictures(
    body: PicturesIn, admin: User = Depends(require_admin), db: Session = Depends(get_session)
) -> dict:
    """Switch IGDB pictures on or off. Off keeps what's saved; pages just
    stop showing pictures."""
    igdb.set_pictures(db, body.on)
    events.record(db, "pictures.on" if body.on else "pictures.off", by=admin)
    db.commit()
    log.info("IGDB pictures switched %s by profile %s", "on" if body.on else "off", admin.id)
    return {"pictures": igdb.pictures_on(db), "cache": igdb.cache_stats()}


@router.delete("/igdb/pictures")
def empty_pictures(admin: User = Depends(require_admin), db: Session = Depends(get_session)) -> dict:
    """Delete the saved IGDB pictures. Pages fetch them again as they're opened."""
    was = igdb.empty_cache()
    log.info("IGDB picture cache emptied by profile %s (%s files)", admin.id, was["files"])
    return {"pictures": igdb.pictures_on(db), "cache": igdb.cache_stats(), "emptied": was}
