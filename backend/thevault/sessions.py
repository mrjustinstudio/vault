"""Signed session tokens for the sign-in cookie, and the sign-ins they
stand for.

A token is ``base64url(user_id:epoch:issued:sid).hmac`` where the
HMAC-SHA256 key is a random secret kept in the settings table (made on
first use). ``epoch`` is the profile's ``session_epoch``: changing or
resetting a password bumps it, which voids every token issued before.
``sid`` is a random id whose SHA-256 is a row of ``sign_ins``: a token
counts only while its row is there, so signing out (deleting the row) ends
it on the server, even for a copy of the cookie.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from .db import note_quietly
from .models import Setting, SignIn, User, utcnow

SECRET_KEY = "session_secret"
MAX_AGE = 30 * 86400


# The most sign-ins one profile keeps; signing in once more drops the one
# least lately used.
MAX_PER_PROFILE = 30
# How often a sign-in's "last used" is written, at most.
SEEN_EVERY = timedelta(minutes=10)
KINDS = ("web", "phone")


@dataclass
class TokenData:
    user_id: int
    epoch: int
    issued: int
    sid: str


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


def make_token(db: Session, user_id: int, epoch: int, sid: str, *, now: float | None = None) -> str:
    issued = int(now if now is not None else time.time())
    payload = f"{user_id}:{epoch}:{issued}:{sid}"
    b64 = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
    return f"{b64}.{_sign(_secret(db), payload)}"


def read_token(db: Session, token: str | None, *, now: float | None = None) -> TokenData | None:
    """The token's contents when its signature is good and it hasn't expired."""
    if not token or "." not in token or len(token) > 512:
        return None
    b64, sig = token.rsplit(".", 1)
    try:
        payload = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
        uid_s, epoch_s, issued_s, sid = payload.split(":")
        uid, epoch, issued = int(uid_s), int(epoch_s), int(issued_s)
    except (ValueError, UnicodeDecodeError):
        return None
    if not sid:
        return None
    if not hmac.compare_digest(_sign(_secret(db), payload), sig):
        return None
    if (now if now is not None else time.time()) - issued > MAX_AGE:
        return None
    return TokenData(user_id=uid, epoch=epoch, issued=issued, sid=sid)


def _digest(sid: str) -> str:
    return hashlib.sha256(sid.encode()).hexdigest()


def aware(when: datetime) -> datetime:
    # SQLite gives the time back without its zone: it is always UTC.
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def start(db: Session, user: User, *, kind: str = "web", label: str = "") -> str:
    """A new sign-in for this profile; gives the token for its cookie (or,
    for a phone, the token it sends). Drops the profile's sign-ins that have
    run out, and its least lately used past MAX_PER_PROFILE. A phone's runs
    out MAX_AGE after it was last used, since it gets a fresh token each
    time it opens (renew); a browser's MAX_AGE after it signed in."""
    now = utcnow()
    cutoff = now - timedelta(seconds=MAX_AGE)
    db.execute(
        delete(SignIn).where(
            SignIn.user_id == user.id,
            or_(
                and_(SignIn.kind == "phone", SignIn.last_seen_at < cutoff),
                and_(SignIn.kind != "phone", SignIn.created_at < cutoff),
            ),
        )
    )
    sid = secrets.token_urlsafe(24)
    db.add(
        SignIn(
            user_id=user.id,
            sid_hash=_digest(sid),
            kind=kind if kind in KINDS else "web",
            label=label[:64],
            created_at=now,
            last_seen_at=now,
        )
    )
    db.flush()
    extra = db.scalars(
        select(SignIn.id)
        .where(SignIn.user_id == user.id)
        .order_by(SignIn.last_seen_at.desc(), SignIn.id.desc())
        .offset(MAX_PER_PROFILE)
    ).all()
    if extra:
        db.execute(delete(SignIn).where(SignIn.id.in_(extra)))
    db.commit()
    return make_token(db, user.id, user.session_epoch, sid)


def renew(db: Session, user: User, data: TokenData) -> str:
    """A fresh token for the same sign-in (a phone opening the app), good
    for another MAX_AGE. Notes it as used now."""
    db.execute(
        update(SignIn)
        .where(SignIn.sid_hash == _digest(data.sid), SignIn.user_id == user.id)
        .values(last_seen_at=utcnow())
    )
    db.commit()
    return make_token(db, user.id, user.session_epoch, data.sid)


def find(db: Session, data: TokenData) -> SignIn | None:
    """The sign-in a good token stands for, or None once it has been ended.
    Notes when it was last used, at most every SEEN_EVERY."""
    row = db.scalar(select(SignIn).where(SignIn.sid_hash == _digest(data.sid)))
    if row is None or row.user_id != data.user_id:
        return None
    now = utcnow()
    if now - aware(row.last_seen_at) > SEEN_EVERY:
        # Never holds up the page: skipped while the database is busy.
        note_quietly(db, update(SignIn).where(SignIn.id == row.id).values(last_seen_at=now))
    return row


def end(db: Session, data: TokenData | None) -> None:
    """Ends the sign-in a token stands for (signing out). Doesn't commit."""
    if data is not None:
        db.execute(delete(SignIn).where(SignIn.sid_hash == _digest(data.sid), SignIn.user_id == data.user_id))


def end_everywhere(db: Session, user: User) -> None:
    """Signs a profile out everywhere: every sign-in row goes, and the new
    session number voids every token made before. Doesn't commit."""
    user.session_epoch += 1
    db.execute(delete(SignIn).where(SignIn.user_id == user.id))
