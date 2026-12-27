"""Signed session tokens for the sign-in cookie.

A token is ``base64url(user_id:epoch:issued).hmac`` where the HMAC-SHA256
key is a random secret kept in the settings table (made on first use).
``epoch`` is the profile's ``session_epoch``: changing or resetting a
password bumps it, which voids every token issued before.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass

from sqlalchemy.orm import Session

from .models import Setting

SECRET_KEY = "session_secret"
MAX_AGE = 30 * 86400


@dataclass
class TokenData:
    user_id: int
    epoch: int
    issued: int


def _secret(db: Session) -> bytes:
    row = db.get(Setting, SECRET_KEY)
    if row is None or not row.value:
        value = secrets.token_hex(32)
        if row is None:
            db.add(Setting(key=SECRET_KEY, value=value))
        else:
            row.value = value
        db.commit()
        return value.encode()
    return row.value.encode()


def _sign(secret: bytes, payload: str) -> str:
    return hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()


def make_token(db: Session, user_id: int, epoch: int, *, now: float | None = None) -> str:
    issued = int(now if now is not None else time.time())
    payload = f"{user_id}:{epoch}:{issued}"
    b64 = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
    return f"{b64}.{_sign(_secret(db), payload)}"


def read_token(db: Session, token: str | None, *, now: float | None = None) -> TokenData | None:
    """The token's contents when its signature is good and it hasn't expired."""
    if not token or "." not in token or len(token) > 512:
        return None
    b64, sig = token.rsplit(".", 1)
    try:
        payload = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
        uid, epoch, issued = (int(x) for x in payload.split(":"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not hmac.compare_digest(_sign(_secret(db), payload), sig):
        return None
    if (now if now is not None else time.time()) - issued > MAX_AGE:
        return None
    return TokenData(user_id=uid, epoch=epoch, issued=issued)
