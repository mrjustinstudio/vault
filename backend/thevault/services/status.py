"""Settings > Status: what this server runs, how big its files are, when
the data was last read and will be next, and checks that fail for real.

``health`` is the small part the open /api/system/health answers with: the
database answers and the data folder takes a write. ``overview`` adds the
rest for admins.
"""

from __future__ import annotations

import logging
import os
import platform
import secrets
import shutil
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import __version__, migrations, urlbase
from ..config import settings
from ..db import SessionLocal
from ..models import LoadRun, utcnow
from ..sources import http as net
from . import backups, games, igdb, library, reference, runner, updates

log = logging.getLogger(__name__)

STARTED_AT = utcnow()
# Less free space than this in the data folder fails its check.
LOW_SPACE = 500 * 1024**2
# The newest backup may be this old while daily backups are on.
BACKUP_LATE = timedelta(hours=26)

SOURCES = (
    (reference.SOURCE, "Consoles, companies and series (Wikipedia and Wikidata)", "Every week"),
    (games.SOURCE, "Game lists (No-Intro and Redump)", "When the lists change (looked at every hour)"),
    (library.SOURCE, "Arcadarr's library", "Every hour"),
    (igdb.SOURCE, "IGDB details and pictures", "Every week"),
)


def _utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value


def _iso(value: datetime | None) -> str | None:
    value = _utc(value)
    return value.isoformat() if value else None


def _folder_size(path: Path) -> int:
    total = 0
    if not path.is_dir():
        return 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def _db_size() -> int:
    total = 0
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{settings.db_path}{suffix}")
        if p.is_file():
            total += p.stat().st_size
    return total


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"name": name, "ok": ok, "detail": detail}


def _database_answers() -> tuple[bool, str]:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True, "The database answers."
    except Exception as e:  # any failure is the answer
        log.error("Health: the database didn't answer: %s", e)
        return False, "The database didn't answer."


def _folder_takes_a_write() -> tuple[bool, str]:
    probe = settings.data_dir / f".write-check-{uuid.uuid4().hex}"
    try:
        probe.write_bytes(b"ok")
        probe.unlink()
        return True, "The data folder takes a write."
    except OSError as e:
        log.error("Health: the data folder took no write: %s", e)
        return False, "The data folder can't be written to."


# Made fresh each time the process starts: after Restart the page knows the
# new process is answering when this changes.
BOOT = secrets.token_hex(8)


def health() -> dict:
    checks = [_database_answers(), _folder_takes_a_write()]
    return {"ok": all(ok for ok, _ in checks), "version": __version__}


def _database_check() -> dict:
    try:
        con = sqlite3.connect(settings.db_path, timeout=10)
        try:
            result = con.execute("PRAGMA quick_check").fetchone()[0]
            con.execute("BEGIN IMMEDIATE")
            con.execute("ROLLBACK")
        finally:
            con.close()
    except sqlite3.Error as e:
        return _check("Database", False, f"The database couldn't be checked: {e}")
    if result != "ok":
        return _check("Database", False, f"SQLite's check found damage: {result}")
    return _check("Database", True, "Readable and writable; SQLite's check found nothing wrong.")


def _space_check() -> dict:
    try:
        free = shutil.disk_usage(settings.data_dir).free
    except OSError as e:
        return _check("Free space", False, f"Couldn't measure it: {e}")
    gb = free / 1024**3
    if free < LOW_SPACE:
        return _check("Free space", False, f"Only {gb:.1f} GB left in the data folder.")
    return _check("Free space", True, f"{gb:.1f} GB free in the data folder.")


def _backup_check(now: datetime) -> dict:
    problem = backups.problem()
    if problem:
        return _check("Backups", False, f"The last daily backup failed: {problem['error']}")
    if not backups.daily_on():
        return _check("Backups", True, "Daily backups are off.")
    newest = backups.latest()
    if newest is None or not newest["created_at"]:
        if now - STARTED_AT < timedelta(hours=2):
            return _check("Backups", True, "The first daily backup comes within an hour of starting.")
        return _check("Backups", False, "There's no backup yet.")
    age = now - datetime.fromisoformat(newest["created_at"])
    if age > BACKUP_LATE:
        old = f"{age.days} days old" if age.days >= 2 else "more than a day old"
        return _check("Backups", False, f"The newest backup is {old}.")
    return _check("Backups", True, "A backup was made in the last day.")


def _configured(source: str) -> bool:
    if source == reference.SOURCE:
        return net.contact() is not None
    if source == games.SOURCE:
        return games.lists_dir() is not None
    if source == library.SOURCE:
        return library.configured()
    return igdb.configured()


def _last(db: Session, source: str, ok_only: bool = False) -> LoadRun | None:
    q = select(LoadRun).where(LoadRun.source == source, LoadRun.finished_at.is_not(None))
    if ok_only:
        q = q.where(LoadRun.ok.is_(True))
    return db.scalar(q.order_by(LoadRun.id.desc()).limit(1))


def _next(source: str, last: LoadRun | None, last_ok: LoadRun | None) -> datetime | None:
    if source == games.SOURCE:
        return None  # whenever the lists change
    if source == library.SOURCE:
        return (_utc(last.finished_at) + timedelta(hours=1)) if last else None
    if last_ok is None:
        return None  # the first load is an admin's to start
    due = _utc(last_ok.finished_at) + runner.REFRESH_EVERY
    if last is not None and last.ok is False and _utc(last.started_at) > _utc(last_ok.finished_at):
        due = max(due, _utc(last.started_at) + timedelta(days=1))
    return due


def _data(db: Session) -> tuple[list[dict], list[dict]]:
    rows, checks = [], []
    for source, title, rule in SOURCES:
        on = _configured(source)
        last, last_ok = _last(db, source), _last(db, source, ok_only=True)
        rows.append(
            {
                "source": source,
                "title": title,
                "rule": rule,
                "configured": on,
                "running": runner.is_running(source),
                "last_ok_at": _iso(last_ok.finished_at) if last_ok else None,
                "last_try": {"at": _iso(last.finished_at), "ok": last.ok, "error": last.error}
                if last
                else None,
                "next_at": _iso(_next(source, last, last_ok)) if on else None,
            }
        )
        if on and last is not None and last.ok is False:
            checks.append(
                _check(title, False, f"The last reading stopped: {last.error or 'no reason given'}")
            )
        elif on and last is not None:
            checks.append(_check(title, True, "The last reading went well."))
    return rows, checks


def _checks(now: datetime, data_checks: list[dict], deep: bool) -> list[dict]:
    """Every check. ``deep`` runs SQLite's own check of the whole database,
    for Status; the menu's count only asks whether the database answers."""
    db_ok, db_detail = _database_answers()
    write_ok, write_detail = _folder_takes_a_write()
    if not db_ok:
        database = _check("Database", False, db_detail)
    elif deep:
        database = _database_check()
    else:
        database = _check("Database", True, db_detail)
    checks = [
        database,
        _check("Data folder", write_ok, write_detail),
        _space_check(),
        _backup_check(now),
    ]
    if settings.background_jobs:
        alive = runner.schedule_alive()
        checks.append(
            _check(
                "Scheduled jobs",
                alive,
                "Running: readings, the daily backup and the version check." if alive else "Stopped.",
            )
        )
    return checks + data_checks


def badge() -> dict:
    """The count on the menu's System link: checks that need a look, and
    whether a new version is out."""
    with SessionLocal() as db:
        _, data_checks = _data(db)
    problems = sum(1 for c in _checks(utcnow(), data_checks, deep=False) if not c["ok"])
    update = updates.status()["available"]
    return {"problems": problems, "update": update, "count": problems + (1 if update else 0)}


def overview() -> dict:
    now = utcnow()
    with SessionLocal() as db:
        data, data_checks = _data(db)
    checks = _checks(now, data_checks, deep=True)
    pictures = reference.picture_dir()
    igdb_pictures = pictures / "igdb"
    all_pictures = _folder_size(pictures)
    igdb_size = _folder_size(igdb_pictures)
    newest = backups.latest()
    return {
        "app": "The Vault",
        "version": __version__,
        "schema": migrations.version_of(settings.db_path),
        "started_at": STARTED_AT.isoformat(),
        "url_base": urlbase.base() or None,
        "runtime": f"Python {platform.python_version()} on {platform.system() or 'an unknown system'}",
        "data_dir": str(settings.data_dir),
        "update": updates.status(),
        "sizes": {
            "database": _db_size(),
            "pictures": all_pictures - igdb_size,
            "igdb_pictures": igdb_size,
            "backups": backups.total_size(),
        },
        "last_backup": newest,
        "next_daily_backup": _iso(backups.next_daily_shown()),
        "data": data,
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
    }
