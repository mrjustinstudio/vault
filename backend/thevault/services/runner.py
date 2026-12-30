"""Runs the data loaders in the background, one at a time.

Downloads refresh every week once they have loaded successfully the first
time; the first load is always started by an admin (Settings page), so a
fresh install never downloads anything by itself. The game lists are local
files, so they are read whenever they change, the first time included.
Arcadarr's library is on the home network and is read every hour. IGDB
starts when its Twitch key is saved, then refreshes weekly too.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from sqlalchemy import select, update

from ..db import SessionLocal
from ..models import LoadRun, utcnow
from . import facts, games, igdb, library, reference

log = logging.getLogger(__name__)

REFRESH_EVERY = timedelta(days=7)
CHECK_EVERY_SECONDS = 3600
LOADERS = {
    reference.SOURCE: reference.run,
    games.SOURCE: games.run,
    library.SOURCE: library.run,
    igdb.SOURCE: igdb.run,
}

# Tests set this so a start runs to the end before returning.
SYNC = False

WAITING = "Waiting for another reading to finish"

_lock = threading.Lock()
_running: dict[str, threading.Thread] = {}
_stop = threading.Event()
# Loaders take turns: two writing at once made SQLite give up with
# "database is locked" (IGDB and Arcadarr's library, Dec 13).
_turn = threading.RLock()


class Busy(Exception):
    """A reading is running, so the database can't be swapped now."""


# Set by close_for_restart: the process is about to stop, so no new reading
# starts (it would be cut off half way).
_closing = False


def close_for_restart() -> None:
    """Refuse every new reading from now on, for a restart. Raises Busy at
    once when a reading or a restore is running."""
    global _closing
    with _lock:
        if any(t.is_alive() for t in _running.values()) or not _turn.acquire(blocking=False):
            raise Busy()
        _turn.release()
        _closing = True


@contextmanager
def exclusive() -> Iterator[None]:
    """No reading runs or starts while this is held (a restore). Raises
    Busy at once when one is running."""
    with _lock:
        if any(t.is_alive() for t in _running.values()) or not _turn.acquire(blocking=False):
            raise Busy()
        try:
            yield
        finally:
            _turn.release()


def is_running(source: str) -> bool:
    with _lock:
        t = _running.get(source)
        return bool(t and t.is_alive())


def start(source: str) -> int | None:
    """Start a loader. Returns its LoadRun id, or None when it is already
    running or The Vault is about to restart."""
    with _lock:
        t = _running.get(source)
        if _closing or (t and t.is_alive()):
            return None
        with SessionLocal() as db:
            row = LoadRun(source=source, stage="Starting")
            db.add(row)
            db.commit()
            run_id = row.id
        if SYNC:
            _running.pop(source, None)
        else:
            t = threading.Thread(target=_work, args=(source, run_id), name=f"load-{source}", daemon=True)
            _running[source] = t
            t.start()
            return run_id
    _work(source, run_id)
    return run_id


def _work(source: str, run_id: int) -> None:
    if not _turn.acquire(blocking=False):
        _set_stage(run_id, WAITING)
        _turn.acquire()
    try:
        LOADERS[source](run_id)
    except Exception:  # the loader records its own failures; this is a last guard
        log.exception("Loader %s crashed", source)
    finally:
        _turn.release()


def _set_stage(run_id: int, stage: str) -> None:
    try:
        with SessionLocal() as db:
            db.execute(update(LoadRun).where(LoadRun.id == run_id).values(stage=stage))
            db.commit()
    except Exception:  # only a progress note; the run goes ahead anyway
        log.exception("Couldn't note the wait for run %s", run_id)


def mark_interrupted() -> None:
    """Runs left unfinished by a restart are marked as stopped."""
    with SessionLocal() as db:
        db.execute(
            update(LoadRun)
            .where(LoadRun.finished_at.is_(None))
            .values(
                ok=False, finished_at=utcnow(), stage="Stopped", error="The app restarted during the run."
            )
        )
        db.commit()


def due(source: str, *, changed: bool = False) -> bool:
    """True when the last good run is more than a week old (and there was
    one), or ``changed`` says it should run again now."""
    with SessionLocal() as db:
        last_ok = db.scalar(
            select(LoadRun.finished_at)
            .where(LoadRun.source == source, LoadRun.ok.is_(True))
            .order_by(LoadRun.finished_at.desc())
            .limit(1)
        )
        if last_ok is None:
            return False
        last_try = db.scalar(
            select(LoadRun.started_at)
            .where(LoadRun.source == source)
            .order_by(LoadRun.started_at.desc())
            .limit(1)
        )
    if last_ok.tzinfo is None:
        last_ok = last_ok.replace(tzinfo=utcnow().tzinfo)
    if last_try is not None and last_try.tzinfo is None:
        last_try = last_try.replace(tzinfo=utcnow().tzinfo)
    now = utcnow()
    # After a failed weekly try, wait a day before the next one.
    if last_try is not None and last_try > last_ok and now - last_try < timedelta(days=1):
        return False
    return changed or now - last_ok > REFRESH_EVERY


def is_due(source: str) -> bool:
    """Downloads refresh weekly; the game lists are read again when they
    change; Arcadarr's library every hour. IGDB also when its matching changed."""
    if source == games.SOURCE:
        return games.due()
    if source == library.SOURCE:
        return library.due()
    if source == igdb.SOURCE:
        return igdb.configured() and due(source, changed=igdb.matching_changed())
    return due(source)


# When the hourly check runs next, for pages that say when something will.
_next_check: datetime | None = None


def next_check() -> datetime | None:
    return _next_check if schedule_alive() else None


def facts_if_stale() -> None:
    """Fill the filter tables after an upgrade, or after a change to how
    they are worked out (services/facts.py), taking turns with the loaders."""
    with _turn:
        with SessionLocal() as db:
            facts.ensure(db)


def _schedule() -> None:
    global _next_check
    try:
        facts_if_stale()
    except Exception:
        log.exception("Working out the filter facts failed")
    while True:
        _next_check = utcnow() + timedelta(seconds=CHECK_EVERY_SECONDS)
        if _stop.wait(CHECK_EVERY_SECONDS):
            break
        for source in LOADERS:
            try:
                if is_due(source) and not is_running(source):
                    log.info("Weekly refresh of %s", source)
                    start(source)
            except Exception:
                log.exception("Weekly refresh check failed")
        daily_jobs()


def daily_jobs() -> None:
    """The daily backup, the check for a new version (each when due) and
    clearing out old events."""
    from . import backups, events, updates

    for job in (backups.run_daily_if_due, updates.check_if_due, events.prune_old):
        try:
            job()
        except Exception:
            log.exception("%s failed", job.__qualname__)


_schedule_thread: threading.Thread | None = None


def start_schedule() -> None:
    global _schedule_thread
    _stop.clear()
    _schedule_thread = threading.Thread(target=_schedule, name="weekly-refresh", daemon=True)
    _schedule_thread.start()


def schedule_alive() -> bool:
    return bool(_schedule_thread and _schedule_thread.is_alive())


def stop_schedule() -> None:
    _stop.set()
