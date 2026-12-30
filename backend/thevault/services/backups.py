"""Backups: a zip of the database without what a reading brings back.

A backup holds every profile, mark, request link, setting and key (the
settings table keeps the connection keys and the sign-in secret), the
catalog's consoles, companies, series and games (marks point at games, and
reading the lists again keeps each game's id), and the reading history. It
leaves out each game's versions and everything read from IGDB, which the
next readings bring back, and the picture files. So a backup contains keys
and password hashes: it must be kept private.

Backups are zip files in <data>/backups: ``vault.db`` and ``backup.json``
(the app's version, the schema, when and why it was made). Daily backups
keep the newest few; ones made by hand, before a restore, before an upgrade
or uploaded stay until deleted.

Before numbered database upgrades run (migrations.py), The Vault makes a
"before-upgrade" backup named for the version that last ran the database:
vault-<when>-before-upgrade-from-0.9.1.zip. Its ``version`` is that old
version, since the data inside is that version's.

Restoring always makes a backup first, then copies the chosen database over
the live one, upgrades it when an older version made it, and reads the game
lists and IGDB again.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete as sql_delete
from sqlalchemy import select

from .. import __version__, migrations
from ..config import settings
from ..models import ApiKey, Setting, SignIn, utcnow
from ..text import json_depth
from ..words import keep, tr

log = logging.getLogger(__name__)

DB_NAME = "vault.db"
MANIFEST = "backup.json"
# Rebuilt by the next readings of the game lists and IGDB (the game filters'
# facts and tags come from IGDB's details, so they go with them).
LEAVE_OUT = (
    "game_versions",
    "igdb_images",
    "igdb_matches",
    "igdb_related",
    "game_facts",
    "game_tags",
    "igdb_games",
)
KINDS = {
    "scheduled": keep("Daily"),
    "manual": keep("Made by hand"),
    "before-restore": keep("Before a restore"),
    "before-upgrade": keep("Before an upgrade"),
    "before-import": keep("Before an import"),
    "uploaded": keep("Uploaded"),
}
# Before-import backups kept for each person; older ones go when their
# next import starts. An import within REUSE_BEFORE_IMPORT of their last
# one reuses that backup (it was made before both), so saving imports over
# and over doesn't copy the database each time.
KEEP_BEFORE_IMPORT = 3
REUSE_BEFORE_IMPORT = timedelta(minutes=10)
# A backup's manifest is a few hundred bytes; its database, without the
# lists and IGDB tables, a few MB. Past these it's not one of ours (or a zip
# bomb), and its database is never unpacked past the disk's free space.
MAX_MANIFEST = 64 * 1024
# The Vault's own manifests nest two deep (the counts). Far deeper isn't one,
# and Python 3.15 would read it, then fail to write the backups list.
MAX_MANIFEST_DEPTH = 8
MAX_DB = 8 * 1024**3
KEEP_FREE = 256 * 1024**2
# Held by a restore and by an import's backup and save, so an import never
# writes while a restore puts another database in place.
RESTORE_LOCK = threading.Lock()
NAME = re.compile(
    r"^vault-(\d{8}-\d{6})(?:-(\d+))?-(" + "|".join(KINDS) + r")"
    r"(?:-from-(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?))?\.zip$"
)
# A daily backup is due when the last one is older than this.
DAILY = timedelta(hours=23, minutes=30)
MAX_UPLOAD = 2 * 1024**3
PROBLEM_KEY = "backups.last_problem"


class BackupError(Exception):
    """A backup file that can't be used, said in plain words."""


def folder(db: Path | None = None) -> Path:
    """The backups folder, beside the database: the data folder's, unless
    another database is named."""
    path = (db.parent if db is not None else settings.data_dir) / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _new_path(kind: str, now: datetime, where: Path | None = None, tag: str | None = None) -> Path:
    where = where or folder()
    stamp = now.strftime("%Y%m%d-%H%M%S")
    end = f"-{kind}-from-{tag}.zip" if tag else f"-{kind}.zip"
    path = where / f"vault-{stamp}{end}"
    n = 2
    while path.exists():
        path = where / f"vault-{stamp}-{n}{end}"
        n += 1
    return path


def _private(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:  # not every file system keeps modes
        pass


def _counts(con: sqlite3.Connection) -> dict:
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    out = {}
    for key, table in (("profiles", "users"), ("marks", "marks"), ("plays", "plays"), ("games", "games")):
        out[key] = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] if table in tables else 0
    return out


def make(
    kind: str = "manual", source: Path | None = None, version: str | None = None, by: int | None = None
) -> dict:
    """Make a backup now. Returns what ``info`` says about it. ``source``
    is the database to back up (the live one unless named). A
    before-upgrade backup names ``version``, the version of The Vault that
    last ran the database, in its file name and as its version. ``by`` is
    the profile whose import it comes before."""
    if kind not in KINDS:
        raise ValueError(kind)
    source = Path(source) if source is not None else settings.db_path
    where = folder(source)
    tag = version if kind == "before-upgrade" and migrations.VERSION_FORM.match(version or "") else None
    now = utcnow()
    final = _new_path(kind, now, where, tag)
    work = Path(tempfile.mkdtemp(prefix="making-", dir=where))
    try:
        copy = work / DB_NAME
        src = sqlite3.connect(source, timeout=30)
        dst = sqlite3.connect(copy)
        try:
            src.backup(dst)
        finally:
            src.close()
        try:
            present = {r[0] for r in dst.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            dst.execute("PRAGMA foreign_keys = OFF")
            for table in LEAVE_OUT:
                if table in present:
                    dst.execute(f"DELETE FROM {table}")
            dst.commit()
            dst.execute("PRAGMA journal_mode = DELETE")
            dst.execute("VACUUM")
            schema = dst.execute("PRAGMA user_version").fetchone()[0]
            counts = _counts(dst)
        finally:
            dst.close()
        manifest = {
            "app": "The Vault",
            # The version the data belongs to: unknown for a before-upgrade
            # backup of a database 0.9.0 made (it didn't record its version).
            "version": tag if kind == "before-upgrade" else __version__,
            "made_by": __version__,
            "schema": schema,
            "created_at": now.isoformat(),
            "kind": kind,
            "counts": counts,
            "left_out": list(LEAVE_OUT),
        }
        if by is not None:
            manifest["by"] = by
        part = work / "backup.zip"
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST, json.dumps(manifest, indent=2))
            zf.write(copy, DB_NAME)
        _private(part)
        os.replace(part, final)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    log.info("Backup made: %s (%s bytes)", final.name, final.stat().st_size)
    return info(final)


def info(path: Path) -> dict:
    m = NAME.match(path.name)
    out = {
        "name": path.name,
        "kind": m.group(3) if m else None,
        "size": path.stat().st_size,
        "created_at": None,
        "version": None,
        "schema": None,
        "counts": None,
    }
    if m:
        stamp = datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=utcnow().tzinfo)
        out["created_at"] = stamp.isoformat()
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = _manifest(zf)
        out.update({k: manifest.get(k, out[k]) for k in ("created_at", "version", "schema", "counts")})
        if isinstance(manifest.get("by"), int):
            out["by"] = manifest["by"]
    except (OSError, KeyError, ValueError, RecursionError, zipfile.BadZipFile, BackupError):
        out["problem"] = "Not a backup The Vault can read."
    return out


def _manifest(zf: zipfile.ZipFile) -> dict:
    """A backup's manifest, read no further than MAX_MANIFEST. Raises
    KeyError when there's none, BackupError or ValueError when it's no manifest."""
    if zf.getinfo(MANIFEST).file_size > MAX_MANIFEST:
        raise BackupError(tr("This isn't a backup of The Vault."))
    with zf.open(MANIFEST) as f:
        raw = f.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        raise BackupError(tr("This isn't a backup of The Vault."))
    if json_depth(raw) > MAX_MANIFEST_DEPTH:
        raise ValueError("not a manifest: nested too deep")
    manifest = json.loads(raw)
    if not isinstance(manifest, dict):
        raise ValueError("not a manifest")
    return manifest


def _order(path: Path) -> tuple[str, int]:
    m = NAME.match(path.name)
    return (m.group(1), int(m.group(2) or 1))


def list_all() -> list[dict]:
    """Newest first."""
    files = [p for p in folder().iterdir() if p.is_file() and NAME.match(p.name)]
    return [info(p) for p in sorted(files, key=_order, reverse=True)]


def path_of(name: str) -> Path | None:
    """The backup file with this name, only ever one in the backups folder.
    It is picked from the folder's own listing, so the name a request sends
    never builds a path; NAME also has no room for a slash or "..". Download,
    delete and restore all find their file here."""
    if not NAME.match(name or ""):
        return None
    return next((p for p in folder().iterdir() if p.name == name and p.is_file()), None)


def delete(name: str) -> bool:
    path = path_of(name)
    if path is None:
        return False
    path.unlink()
    log.info("Backup deleted: %s", name)
    return True


def prune(keep: int) -> list[str]:
    """Delete daily backups beyond the newest ``keep``."""
    daily = [b for b in list_all() if b["kind"] == "scheduled"]
    gone = []
    for b in daily[max(keep, 1) :]:
        if delete(b["name"]):
            gone.append(b["name"])
    return gone


def prune_before_import() -> list[str]:
    """Delete each person's before-import backups beyond their newest few,
    so one person's imports never take away the backup from before someone
    else's. (Ones from before 0.10.0-beta.4 name nobody and count as one.)"""
    gone = []
    seen: dict[int | None, int] = {}
    for b in [b for b in list_all() if b["kind"] == "before-import"]:
        who = b.get("by")
        seen[who] = seen.get(who, 0) + 1
        if seen[who] > KEEP_BEFORE_IMPORT and delete(b["name"]):
            gone.append(b["name"])
    return gone


def recent_before_import(by: int) -> dict | None:
    """This person's before-import backup from the last few minutes, if any."""
    since = utcnow() - REUSE_BEFORE_IMPORT
    for b in list_all():
        if b["kind"] != "before-import" or b.get("by") != by or not b.get("created_at"):
            continue
        try:
            made = datetime.fromisoformat(b["created_at"])
        except ValueError:
            continue
        if made.tzinfo is None:
            made = made.replace(tzinfo=since.tzinfo)
        if made >= since:
            return b
    return None


def latest() -> dict | None:
    found = list_all()
    return found[0] if found else None


def total_size() -> int:
    return sum(p.stat().st_size for p in folder().iterdir() if p.is_file())


# ---- Checking and restoring ----


def _check_db(path: Path) -> dict:
    """What a restore needs from a backup's database, or BackupError."""
    try:
        con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise BackupError(tr("The backup's database can't be opened.")) from e
    try:
        try:
            ok = con.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        except sqlite3.DatabaseError as e:
            raise BackupError(tr("The backup's database is damaged.")) from e
        if ok != "ok":
            raise BackupError(tr("The backup's database is damaged."))
        if not {"users", "settings"} <= tables:
            raise BackupError(tr("This isn't a backup of The Vault."))
        # The Vault makes no triggers or views: one in a backup (someone
        # else's, say) could undo changes made after the restore.
        extra = con.execute(
            "SELECT count(*) FROM sqlite_master WHERE type IN ('trigger', 'view')"
        ).fetchone()[0]
        if extra:
            raise BackupError(
                tr(
                    "The backup's database has parts The Vault never makes (triggers or views), so it can't be used."
                )
            )
        schema = con.execute("PRAGMA user_version").fetchone()[0]
        if schema > migrations.LATEST:
            raise BackupError(tr("A newer version of The Vault made this backup. Update The Vault first."))
        admins = con.execute("SELECT count(*) FROM users WHERE role = 'admin' AND is_active").fetchone()[0]
        if not admins:
            raise BackupError(tr("The backup has no admin, so no one could sign in to it."))
        return {"schema": schema, "counts": _counts(con)}
    finally:
        con.close()


def _unpack(path: Path, into: Path) -> Path:
    """The backup's database, unpacked into ``into`` and checked. Never
    unpacks past MAX_DB or the disk's free space (less KEEP_FREE), whatever
    size the zip claims."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if DB_NAME not in names or MANIFEST not in names:
                raise BackupError(tr("This isn't a backup of The Vault."))
            manifest = _manifest(zf)
            if manifest.get("app") != "The Vault":
                raise BackupError(tr("This isn't a backup of The Vault."))
            room = min(MAX_DB, shutil.disk_usage(into).free - KEEP_FREE)
            if zf.getinfo(DB_NAME).file_size > room:
                raise BackupError(tr("There isn't room on the disk to unpack this backup."))
            target = into / DB_NAME
            with zf.open(DB_NAME) as src, open(target, "wb") as dst:
                written = 0
                while chunk := src.read(1024 * 1024):
                    written += len(chunk)
                    if written > room:
                        raise BackupError(tr("There isn't room on the disk to unpack this backup."))
                    dst.write(chunk)
    except (zipfile.BadZipFile, ValueError, RecursionError, OSError, KeyError) as e:
        raise BackupError(tr("This isn't a backup of The Vault.")) from e
    _check_db(target)
    return target


def upload_folder() -> Path:
    """A new folder for an upload as it comes in; save_upload removes it."""
    return Path(tempfile.mkdtemp(prefix="upload-", dir=folder()))


def save_upload(part: Path) -> dict:
    """Keep an uploaded backup (the file ``part``, in a folder from
    upload_folder) in the folder after checking it. The upload's folder
    goes either way."""
    work = part.parent
    try:
        if part.stat().st_size > MAX_UPLOAD:
            raise BackupError(tr("That file is too big to be a backup."))
        _unpack(part, work)
        _private(part)
        path = _new_path("uploaded", utcnow())
        os.replace(part, path)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    log.info("Backup uploaded: %s", path.name)
    return info(path)


def _copy_db(source: Path, target: Path) -> None:
    src = sqlite3.connect(source)
    dst = sqlite3.connect(target, timeout=30)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()


def _put_back(name: str, work: Path) -> bool:
    """Copy the database in backup ``name`` (just made) over the live one.
    False when that failed too."""
    from ..db import engine

    path = path_of(name)
    if path is None:
        return False
    back = work / "put-back"
    back.mkdir(exist_ok=True)
    try:
        with zipfile.ZipFile(path) as zf, zf.open(DB_NAME) as src, open(back / DB_NAME, "wb") as dst:
            shutil.copyfileobj(src, dst)
        engine.dispose()
        _copy_db(back / DB_NAME, settings.db_path)
        migrations.upgrade(settings.db_path, backup=False)
    except Exception:
        log.exception("Putting the live database back failed; it is in the backup %s", name)
        return False
    return True


def restore(name: str) -> dict:
    """Put a listed backup in place of the live database. Makes a backup of
    the live one first. Raises BackupError, or runner.Busy while a reading runs."""
    from ..db import SessionLocal, engine
    from . import games, igdb, runner

    path = path_of(name)
    if path is None:
        raise BackupError(tr("No such backup."))
    work = Path(tempfile.mkdtemp(prefix="restore-", dir=folder()))
    try:
        db_file = _unpack(path, work)
        # Brought up to this version aside, so a step that fails leaves the
        # live database as it is. No second backup: the chosen one is the
        # copy from before this upgrade.
        try:
            migrations.upgrade(db_file, backup=False)
        except migrations.StartProblem as e:
            log.warning("Restore of %s stopped: its upgrade failed: %s", name, e)
            raise BackupError(
                tr("This backup couldn't be brought up to this version of The Vault. Nothing was changed.")
            ) from e
        with RESTORE_LOCK, runner.exclusive():
            first = make("before-restore")
            # The sign-ins and API keys live now: a restored one counts only
            # if it is still one of these, so a sign-in ended or a key
            # revoked since the backup (a lost phone, a leaked key) doesn't
            # come back.
            with SessionLocal() as db:
                live = set(db.scalars(select(SignIn.sid_hash)))
                live_keys = set(db.scalars(select(ApiKey.key_hash)))
            engine.dispose()
            failed: Exception | None = None
            put_back = True
            try:
                _copy_db(db_file, settings.db_path)
            except Exception as e:
                # Half copied: put back the database from just before.
                log.error("Restore of %s failed while copying; putting the live database back", name)
                put_back = _put_back(first["name"], work)
                failed = e
            engine.dispose()
            with SessionLocal() as db:
                if failed is None:
                    ended = [i for i, h in db.execute(select(SignIn.id, SignIn.sid_hash)) if h not in live]
                    for at in range(0, len(ended), 500):
                        db.execute(sql_delete(SignIn).where(SignIn.id.in_(ended[at : at + 500])))
                    gone = [
                        i for i, h in db.execute(select(ApiKey.id, ApiKey.key_hash)) if h not in live_keys
                    ]
                    for at in range(0, len(gone), 500):
                        db.execute(sql_delete(ApiKey).where(ApiKey.id.in_(gone[at : at + 500])))
                    db.commit()
                # Read the lists again: the backup has no game versions.
                row = db.get(Setting, games.SEEN_KEY)
                if row is not None:
                    db.delete(row)
                    db.commit()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    started = []
    if games.lists_dir() is not None:
        runner.start(games.SOURCE)
        started.append(games.SOURCE)
    if igdb.configured():
        runner.start(igdb.SOURCE)
        started.append(igdb.SOURCE)
    if failed is not None and not put_back:
        raise BackupError(
            tr(
                "The restore didn't finish, and putting back the database from before didn't work either. "
                "Restore the backup {name} once the problem in the log is fixed.",
                name=first["name"],
            )
        ) from failed
    if failed is not None:
        # Game versions and IGDB details aren't in backups: read again above.
        raise BackupError(
            tr("The restore didn't finish, so The Vault put back the database it had.")
        ) from failed
    log.warning("Backup restored: %s (the live database was saved first as %s)", name, first["name"])
    return {"restored": info(path), "backup_first": first, "reading_again": started}


# ---- The daily backup ----


def _setting(key: str, default: str) -> str:
    from .. import server_settings
    from ..db import SessionLocal

    with SessionLocal() as db:
        return server_settings.read_all(db).get(key, default)


def daily_on() -> bool:
    return _setting("backup_daily", "on") == "on"


def keep() -> int:
    try:
        return max(1, min(30, int(_setting("backup_keep", "7"))))
    except ValueError:
        return 7


def last_daily() -> dict | None:
    daily = [b for b in list_all() if b["kind"] == "scheduled"]
    return daily[0] if daily else None


def next_daily() -> datetime | None:
    if not daily_on():
        return None
    last = last_daily()
    if last is None or not last["created_at"]:
        return utcnow()
    return datetime.fromisoformat(last["created_at"]) + DAILY


def next_daily_shown() -> datetime | None:
    """When the daily backup will really be made: when it's due, or the
    hourly check after that."""
    due = next_daily()
    if due is None:
        return None
    from . import runner

    check = runner.next_check()
    return max(due, check) if check else due


def problem() -> dict | None:
    from ..db import SessionLocal

    with SessionLocal() as db:
        row = db.get(Setting, PROBLEM_KEY)
        return json.loads(row.value) if row is not None and row.value else None


def _note_problem(text: str | None) -> None:
    from ..db import SessionLocal

    with SessionLocal() as db:
        row = db.get(Setting, PROBLEM_KEY)
        value = json.dumps({"at": utcnow().isoformat(), "error": text}) if text else ""
        if row is None:
            db.add(Setting(key=PROBLEM_KEY, value=value))
        else:
            row.value = value
        db.commit()


def run_daily_if_due() -> dict | None:
    """The scheduler's hourly call: make the daily backup when it's due."""
    due = next_daily()
    if due is None or due > utcnow():
        return None
    try:
        made = make("scheduled")
        prune(keep())
    except Exception as e:
        log.exception("The daily backup failed")
        _note_problem(str(e) or e.__class__.__name__)
        return None
    _note_problem(None)
    return made
