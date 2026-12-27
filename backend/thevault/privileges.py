"""Running as a plain user inside Docker.

The image starts as root, the way the *arr images do, only long enough to
give the data folder to the user and group named by PUID and PGID (the
image sets 1000 and 1000), then drops to them before anything else runs:
the server, and every ``thevault`` command run with ``docker exec``.

Nothing happens when PUID isn't set (running outside Docker), when the
process isn't root (``user:`` in a compose file), or when PUID is 0.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _number(name: str) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        value = int(raw)
    except ValueError:
        raise SystemExit(f"{name} must be a number, like 1000 (it is {raw!r}).") from None
    if value < 0:
        raise SystemExit(f"{name} can't be negative (it is {value}).")
    return value


def _owner(path: Path) -> tuple[int, int]:
    st = os.lstat(path)
    return st.st_uid, st.st_gid


def _chown(path: Path, uid: int, gid: int) -> None:
    os.lchown(path, uid, gid)


def _warn(message: str) -> None:
    print(f"The Vault: {message}", file=sys.stderr, flush=True)


def _needs_handing_over(folder: Path, ids: tuple[int, int]) -> bool:
    """A folder made by an older image that ran as root, or a changed PUID,
    shows on the folder itself or its first level (vault.db, logs, pictures):
    anything deeper was written by the same user as its parent."""
    if _owner(folder) != ids:
        return True
    return any(_owner(child) != ids for child in folder.iterdir())


def hand_over(folder: Path, uid: int, gid: int) -> int:
    """Give everything in the data folder to uid:gid. Returns how many
    entries changed hands."""
    ids = (uid, gid)
    if not _needs_handing_over(folder, ids):
        return 0
    changed = 0
    paths = [folder]
    for root, dirs, files in os.walk(folder):
        paths.extend(Path(root) / name for name in dirs + files)
    for path in paths:
        try:
            if _owner(path) != ids:
                _chown(path, uid, gid)
                changed += 1
        except OSError as e:
            _warn(f"couldn't give {path} to {uid}:{gid} ({e}).")
    return changed


def drop_root(data_dir: Path) -> None:
    geteuid = getattr(os, "geteuid", None)
    if geteuid is None or geteuid() != 0 or not os.environ.get("PUID", "").strip():
        return
    uid = _number("PUID")
    gid = _number("PGID") if os.environ.get("PGID", "").strip() else uid
    if uid == 0:
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    changed = hand_over(data_dir, uid, gid)
    if changed:
        _warn(f"gave {changed} files and folders in {data_dir} to {uid}:{gid}.")
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    if not os.access(data_dir, os.W_OK):
        raise SystemExit(
            f"The Vault runs as {uid}:{gid} and can't write to {data_dir}. "
            "Set PUID and PGID to the owner of the data folder, or give the folder to them."
        )
