"""The one-time setup code for the first admin.

Being on the home network isn't proof enough: behind Docker, a visitor from
the internet can arrive from a private address too. So while there are no
profiles, the server makes a code, writes it to its log at start-up and to
``setup-code.txt`` in the data folder, and the first-admin form asks for it.
Only someone who can read the server's log or files can make the admin.
Once the admin exists, the file is deleted and the code is useless.
"""

from __future__ import annotations

import hmac
import logging
import re
import secrets
from pathlib import Path

from .config import settings

log = logging.getLogger(__name__)

FILE_NAME = "setup-code.txt"
# No 0/O or 1/I, so it's easy to copy by eye. 12 characters, about 60 bits.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
GROUPS, GROUP_SIZE = 3, 4
_SHAPE = re.compile(rf"^[{ALPHABET}]{{{GROUPS * GROUP_SIZE}}}$")


def path() -> Path:
    return settings.data_dir / FILE_NAME


def _plain(code: str) -> str:
    """The code without dashes or spaces, in capitals: how people type it varies."""
    return re.sub(r"[\s-]", "", code or "").upper()


def _shown(plain: str) -> str:
    return "-".join(plain[i : i + GROUP_SIZE] for i in range(0, len(plain), GROUP_SIZE))


def current() -> str | None:
    """The code waiting in the data folder, or None."""
    try:
        plain = _plain(path().read_text(encoding="utf-8"))
    except OSError:
        return None
    return _shown(plain) if _SHAPE.match(plain) else None


def ensure() -> str:
    """The waiting code, made (and saved) first if there isn't one. A restart
    keeps the same code, so one copied from an older log still works."""
    code = current()
    if code:
        return code
    code = _shown("".join(secrets.choice(ALPHABET) for _ in range(GROUPS * GROUP_SIZE)))
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(code + "\n", encoding="utf-8")
    try:
        target.chmod(0o600)
    except OSError:
        pass
    return code


def announce() -> str:
    """Make sure there's a code and write it to the log, for a fresh install."""
    code = ensure()
    log.warning(
        "No admin profile yet. To make one, open The Vault and enter this setup code: %s (it's also in %s)",
        code,
        path(),
    )
    return code


def matches(given: str | None) -> bool:
    code = current()
    if not code:
        return False
    return hmac.compare_digest(_plain(given or "").encode(), _plain(code).encode())


def clear() -> None:
    try:
        path().unlink(missing_ok=True)
    except OSError as e:
        log.warning("Couldn't delete %s (%s); it's no use to anyone now", path(), e)
