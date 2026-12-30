"""Password hashing and the rules a new password must meet.

PBKDF2-SHA256, 600,000 iterations (OWASP 2023), 16-byte random salt per
password. Stored as ``pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>``.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from .words import tr

ITERATIONS = 600_000
MIN_LENGTH = 8
MAX_LENGTH = 256

# Checked against when the user name doesn't exist, so a wrong user name
# takes as long to refuse as a wrong password.
_DUMMY = None


def hash_password(password: str, *, iterations: int | None = None) -> str:
    iterations = iterations or ITERATIONS
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        _burn(password)
        return False
    try:
        scheme, iters, salt_hex, hash_hex = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), hash_hex)


def _burn(password: str) -> None:
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password("not a real password")
    verify_password(password, _DUMMY)


def password_problem(password: str, username: str | None = None) -> str | None:
    """Why ``password`` can't be used, or None when it's fine."""
    if len(password) < MIN_LENGTH:
        return tr("Passwords need at least {n} characters.", n=MIN_LENGTH)
    if len(password) > MAX_LENGTH:
        return tr("Passwords can have at most {n} characters.", n=MAX_LENGTH)
    if not password.strip():
        return tr("Passwords can't be only spaces.")
    if username and password.strip().lower() == username.strip().lower():
        return tr("The password can't be the same as the user name.")
    return None
