"""The "Copy diagnostics" report (STUDIO-GAPS.md, gap 7): plain text an admin
can paste into a problem report. It says how this server is doing and leaves
out names, addresses, keys and file paths.

Two layers keep those out. The report's own lines only ever hold counts,
versions, times, sizes and yes/no. Every bit of text that came from outside
(a check's detail, a reading's error, a log line) goes through ``scrub``: the
values this server knows are private (people's names, the contact, the data
folder, connection addresses and keys) are replaced first, then anything that
looks like an email, a web or network address, a file path or a key.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from .. import __version__, connections, logbuffer, urlbase
from ..config import settings
from ..db import SessionLocal
from ..models import ROLE_ADMIN, ApiKey, Console, Game, Mark, Play, User
from . import backups
from . import status as status_service

RECENT_PROBLEMS = 20
LINE_MAX = 300
# The most of a line the patterns below look at: some take time that grows
# with the square of a line's length.
SCRUB_MAX = 2000

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LINK = re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://\S+")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?\b")
# IPv6: one with "::", or with at least five colons (so a time like 12:34:56
# stays).
_IPV6 = re.compile(r"(?i)(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])")
# Folders before the last may have spaces in them ("/volume1/Game Lists/x.dat").
_WIN_PATH = re.compile(
    r"(?i)(?<![\w])(?:[a-z]:[\\/]|\\\\)(?:[^\s'\"<>|\\/]+(?: [^\s'\"<>|\\/]+)*[\\/])*[^\s'\"<>|]*"
)
_POSIX_PATH = re.compile(r"(?<![\w.~])~?/(?:[\w.@+-]+(?: [\w.@+-]+)*/)+[\w.@+-]*")
# Host names: ones ending in a well-known or home-network ending, or with at
# least three parts that don't end like a file name.
_TLDS = (
    "com|net|org|io|me|app|dev|info|biz|us|uk|de|ca|eu|xyz|cloud|site|online|tv|studio|"
    "local|lan|home|internal|arpa|localdomain|corp|box"
)
_FILE_ENDINGS = {
    "db", "log", "json", "py", "jpg", "jpeg", "png", "gif", "webp", "zip", "gz", "txt", "csv",
    "dat", "xml", "html", "js", "css", "bak", "tmp", "sqlite", "wal", "shm", "dll", "exe",
}  # fmt: skip
_HOST_TLD = re.compile(r"(?i)\b(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:" + _TLDS + r")\b(?::\d{1,5})?")
_HOST_LONG = re.compile(r"(?i)\b(?:[a-z0-9-]+\.){2,}([a-z]{2,24})\b")
# The first-admin setup code (XXXX-XXXX-XXXX), which the log shows on purpose.
_SETUP_CODE = re.compile(r"\b[A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,}\b")
# Long runs of letters, digits, dashes and underscores: keys, tokens, ids.
_TOKEN = re.compile(r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b")


def private_values() -> list[str]:
    """What this server knows is private, longest first."""
    values: set[str] = set()
    with SessionLocal() as db:
        for row in db.execute(select(User.username, User.display_name, User.requestarr_name)):
            values.update(v for v in row if v)
    values.add(connections.contact()[0])
    values.add(str(settings.data_dir))
    values.add(str(settings.db_path))
    for folder in (settings.data_dir, settings.lists_dir):
        if folder:
            values.add(str(folder))
            values.add(str(Path(folder).resolve()))
    values.add(urlbase.base() or "")
    for service in connections.SERVICES:
        conn = connections.get(service)
        values.update((conn.url, conn.key))
        host = re.sub(r"(?i)^https?://", "", conn.url).split("/")[0]
        values.add(host)
        values.add(host.rsplit(":", 1)[0])
    app = connections.igdb()
    values.update((app.client_id, app.secret))
    return sorted((v.strip() for v in values if v and len(v.strip()) >= 2), key=len, reverse=True)


def scrub(text: str | None, private: list[str]) -> str:
    """``text`` with names, addresses, keys and file paths taken out."""
    if not text:
        return ""
    text = " ".join(str(text).split())
    # Private values first, on the whole line (a plain search, so a long
    # line costs little): a name of several words can't be cut in half.
    for value in private:
        text = re.sub(r"(?i)(?<!\w)" + re.escape(value) + r"(?!\w)", "[private]", text)
    if len(text) > SCRUB_MAX:
        # Then cut, and drop the word the cut goes through, so no half of
        # a key or address is left for the patterns to miss.
        text = text[: SCRUB_MAX + 1].rsplit(" ", 1)[0] if " " in text[:SCRUB_MAX] else ""
        text += " …"
    text = logbuffer.redact(text)
    text = _LINK.sub("[link]", text)
    text = _EMAIL.sub("[email]", text)
    text = _WIN_PATH.sub("[path]", text)
    text = _POSIX_PATH.sub("[path]", text)
    text = _IPV4.sub("[address]", text)
    text = _IPV6.sub(
        lambda m: "[address]" if "::" in m.group(0) or m.group(0).count(":") >= 5 else m.group(0), text
    )
    text = _HOST_TLD.sub("[address]", text)
    text = _HOST_LONG.sub(lambda m: m.group(0) if m.group(1).lower() in _FILE_ENDINGS else "[address]", text)
    text = _SETUP_CODE.sub("[key]", text)
    text = _TOKEN.sub("[key]", text)
    return text[:LINE_MAX]


def _size(n: int | None) -> str:
    n = n or 0
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _many(n: int, one: str, more: str | None = None) -> str:
    return f"{n} {one if n == 1 else more or one + 's'}"


def _when(iso: str | None) -> str:
    if not iso:
        return "never"
    try:
        stamp = datetime.fromisoformat(iso)
    except ValueError:
        return "unknown"
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _counts() -> dict[str, int]:
    with SessionLocal() as db:

        def count(model, *where) -> int:
            return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

        return {
            "consoles": count(Console),
            "games": count(Game),
            "profiles": count(User),
            "admins": count(User, User.role == ROLE_ADMIN),
            "marks": count(Mark),
            "plays": count(Play),
            "keys": count(ApiKey),
        }


def report() -> str:
    private = private_values()
    o = status_service.overview()
    c = _counts()
    up = o["update"]
    sizes = o["sizes"]
    newest = o["last_backup"]
    lines = [
        f"The Vault diagnostics, made {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        "Names, addresses, keys and file paths are left out.",
        "",
        f"Version: {__version__} (database schema {o['schema']})",
        f"Runtime: {scrub(o['runtime'], private)}",
        f"Started: {_when(o['started_at'])}",
        f"Served under a sub-path: {'yes' if o['url_base'] else 'no'}",
        f"Scheduled jobs: {'on' if settings.background_jobs else 'off'}",
        "Checking for new versions: "
        + (
            f"on, newest {scrub((up.get('latest') or {}).get('version'), private) or 'not known yet'}"
            + (f", last check: {scrub(up['problem'], private)}" if up.get("problem") else "")
            if up["enabled"]
            else "off"
        ),
        f"Sizes: database {_size(sizes['database'])}, pictures {_size(sizes['pictures'])}, "
        f"IGDB pictures {_size(sizes['igdb_pictures'])}, backups {_size(sizes['backups'])}",
        "Counts: "
        + ", ".join(
            (
                _many(c["consoles"], "console"),
                _many(c["games"], "game"),
                f"{_many(c['profiles'], 'user')} ({_many(c['admins'], 'admin')})",
                _many(c["marks"], "mark"),
                _many(c["plays"], "play status", "play statuses"),
                _many(c["keys"], "API key"),
            )
        ),
        f"Daily backups: {'on' if backups.daily_on() else 'off'}; newest backup "
        f"{_when(newest['created_at']) if newest else 'none'}; next {_when(o['next_daily_backup'])}",
        "",
        "Checks:",
    ]
    for check in o["checks"]:
        state = "OK" if check["ok"] else "Problem"
        lines.append(f"  {state}: {scrub(check['name'], private)}: {scrub(check['detail'], private)}")
    lines += ["", "Data:"]
    for d in o["data"]:
        parts = ["set up" if d["configured"] else "not set up"]
        if d["running"]:
            parts.append("reading now")
        parts.append(f"last good {_when(d['last_ok_at'])}")
        if d["last_try"]:
            t = d["last_try"]
            result = "went well" if t["ok"] else f"stopped: {scrub(t['error'], private) or 'no reason given'}"
            parts.append(f"last try {_when(t['at'])} {result}")
        if d["next_at"]:
            parts.append(f"next {_when(d['next_at'])}")
        lines.append(f"  {d['title']}: {', '.join(parts)}")
    problems = logbuffer.buffer.query(level="WARNING", limit=RECENT_PROBLEMS)
    lines += ["", f"Recent warnings and errors (newest first, up to {RECENT_PROBLEMS}):"]
    if not problems:
        lines.append("  none")
    for e in problems:
        first = (e["exception"] or "").strip().splitlines()[-1:] if e["exception"] else []
        extra = f" ({scrub(first[0], private)})" if first else ""
        lines.append(
            f"  {_when(e['time'])} {e['level']} {e['logger']}: {scrub(e['message'], private)}{extra}"
        )
    return "\n".join(lines) + "\n"
