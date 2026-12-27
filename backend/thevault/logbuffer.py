"""Log capture for the Logs page.

``install()`` attaches two handlers to the root logger, plus ``uvicorn.error``,
which does not propagate to root:

- a ring buffer of the newest records, which the Logs page reads and filters;
- a rotating file in ``<data_dir>/logs``, so logs survive restarts and can be
  downloaded from the Logs page.

Secrets are redacted before a record is stored or written: API keys, tokens,
passwords and tracker passkeys, which turn up in indexer download URLs and
client errors.
"""

from __future__ import annotations

import collections
import logging
import logging.handlers
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

MAX_RECORDS = 5000
MAX_MESSAGE = 20_000
LOG_DIR_NAME = "logs"
LOG_FILE = "vault.log"
FILE_BYTES = 2_000_000
FILE_COUNT = 5
FILE_NAME_RE = re.compile(r"^vault\.log(\.[1-9][0-9]*)?$")

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

_SECRET_KEYS = (
    r"api[_-]?key|apikey|x-api-key|access[_-]?token|refresh[_-]?token|token|"
    r"passkey|password|passwd|secret|mam_id|authkey|torrent_pass|session[_-]?id|sid"
)
_REDACTIONS = (
    # key=value, key: value, "key": "value"
    re.compile(r"(?i)\b(" + _SECRET_KEYS + r")([\"']?\s*[=:]\s*[\"']?)([^\s&\"',;}\]]+)"),
    # Authorization: Bearer <token> / Basic <creds>
    re.compile(r"(?i)\b(bearer|basic)(\s+)([A-Za-z0-9._~+/=\-]{8,})"),
    # passkeys in tracker paths: /announce/<key>, /rss/<key>, /download/<key>
    re.compile(r"(?i)(/(?:announce|rss|download|dl)/)()([A-Za-z0-9]{16,})"),
)


def redact(text: str) -> str:
    """Replace secret values in ``text`` with ``***``."""
    if not text:
        return text
    for rx in _REDACTIONS:
        text = rx.sub(lambda m: m.group(1) + m.group(2) + "***", text)
    return text


def level_number(name: str | None) -> int:
    """Numeric level for a name like ``"warning"``; 0 for blank or unknown."""
    if not name:
        return 0
    n = logging.getLevelName(name.upper())
    return n if isinstance(n, int) else 0


class BufferHandler(logging.Handler):
    """Keeps the newest ``capacity`` records as plain dicts, oldest dropped first."""

    def __init__(self, capacity: int = MAX_RECORDS) -> None:
        super().__init__(level=logging.DEBUG)
        self._buf_lock = threading.Lock()
        self._records: collections.deque[dict] = collections.deque(maxlen=capacity)
        self._next_id = 1

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = redact(record.getMessage())[:MAX_MESSAGE]
            exception = None
            if record.exc_info:
                exception = redact(logging.Formatter().formatException(record.exc_info))
            elif record.exc_text:
                exception = redact(record.exc_text)
            stamp = datetime.fromtimestamp(record.created, UTC)
            with self._buf_lock:
                entry = {
                    "id": self._next_id,
                    "time": stamp.isoformat(timespec="milliseconds"),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": message,
                    "exception": exception,
                }
                self._next_id += 1
                self._records.append(entry)
        except Exception:  # never let logging break the caller
            self.handleError(record)

    def query(
        self,
        *,
        level: str | None = None,
        q: str | None = None,
        before_id: int | None = None,
        limit: int = 200,
    ) -> list[dict]:
        """Newest first. ``level`` is a minimum; ``q`` matches message, component
        or exception text, case-insensitively; ``before_id`` pages to older rows."""
        floor = level_number(level)
        needle = (q or "").strip().lower()
        with self._buf_lock:
            items = list(self._records)
        out: list[dict] = []
        for e in reversed(items):
            if before_id is not None and e["id"] >= before_id:
                continue
            if floor and level_number(e["level"]) < floor:
                continue
            if needle and needle not in (f"{e['message']}\n{e['logger']}\n{e['exception'] or ''}".lower()):
                continue
            out.append(e)
            if len(out) >= limit:
                break
        return out

    def counts(self) -> dict[str, int]:
        with self._buf_lock:
            items = list(self._records)
        c = collections.Counter(e["level"] for e in items)
        return {lvl: c.get(lvl, 0) for lvl in LEVELS}

    def clear(self) -> int:
        with self._buf_lock:
            n = len(self._records)
            self._records.clear()
        return n

    def __len__(self) -> int:
        with self._buf_lock:
            return len(self._records)


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


FILE_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"

buffer = BufferHandler()
_lock = threading.Lock()
_log_dir: Path | None = None
_file_handler: logging.Handler | None = None
_TARGETS = ("", "uvicorn.error")


class RedactArgs(logging.Filter):
    """For uvicorn's access lines, which go to the console: webhook
    addresses carry a token in the query."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        return True


_access_filter = RedactArgs()


def install(data_dir: Path | str | None) -> Path | None:
    """Attach the buffer (always) and the rotating file (when ``data_dir`` is
    writable). Safe to call more than once. Returns the log folder, or None."""
    global _log_dir, _file_handler
    with _lock:
        for name in _TARGETS:
            lg = logging.getLogger(name)
            if buffer not in lg.handlers:
                lg.addHandler(buffer)
        access = logging.getLogger("uvicorn.access")
        if _access_filter not in access.filters:
            access.addFilter(_access_filter)
        if data_dir is None:
            return _log_dir
        wanted = Path(data_dir) / LOG_DIR_NAME
        if _file_handler is not None and _log_dir == wanted:
            return _log_dir
        try:
            wanted.mkdir(parents=True, exist_ok=True)
            fh = logging.handlers.RotatingFileHandler(
                wanted / LOG_FILE, maxBytes=FILE_BYTES, backupCount=FILE_COUNT, encoding="utf-8"
            )
        except OSError as e:
            logging.getLogger(__name__).warning("Log files are off: cannot write %s (%s)", wanted, e)
            return None
        fh.setFormatter(RedactingFormatter(FILE_FORMAT))
        fh.setLevel(logging.DEBUG)
        for name in _TARGETS:
            lg = logging.getLogger(name)
            if _file_handler is not None and _file_handler in lg.handlers:
                lg.removeHandler(_file_handler)
            lg.addHandler(fh)
        if _file_handler is not None:
            _file_handler.close()
        _file_handler, _log_dir = fh, wanted
        return _log_dir


def uninstall() -> None:
    """Detach both handlers (tests)."""
    global _log_dir, _file_handler
    with _lock:
        for name in _TARGETS:
            lg = logging.getLogger(name)
            if buffer in lg.handlers:
                lg.removeHandler(buffer)
            if _file_handler is not None and _file_handler in lg.handlers:
                lg.removeHandler(_file_handler)
        if _file_handler is not None:
            _file_handler.close()
        _file_handler, _log_dir = None, None


def log_dir() -> Path | None:
    return _log_dir


def list_files() -> list[dict]:
    """The current log file and its rotated copies, newest first."""
    d = _log_dir
    if d is None or not d.is_dir():
        return []
    files = []
    for p in d.iterdir():
        if p.is_file() and FILE_NAME_RE.match(p.name):
            st = p.stat()
            files.append(
                {
                    "name": p.name,
                    "size": st.st_size,
                    "modified": datetime.fromtimestamp(st.st_mtime, UTC).isoformat(timespec="seconds"),
                }
            )
    files.sort(key=lambda f: 0 if f["name"] == LOG_FILE else int(f["name"].rsplit(".", 1)[1]))
    return files


def file_path(name: str) -> Path | None:
    """Path of a log file by its bare name, or None if the name is not a log file."""
    d = _log_dir
    if d is None or not FILE_NAME_RE.match(name or ""):
        return None
    p = d / name
    # Reviewed: FILE_NAME_RE allows only vault.log and vault.log.N, so the name can't leave the folder.
    # codeql[py/path-injection]
    return p if p.is_file() else None
