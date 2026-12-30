"""API keys: made by an admin on Settings > API, sent as the X-Api-Key header.

A key is "vault_" and 43 random characters; only its SHA-256 is stored, so
it can be shown just once. A key acts as the profile that made it: it stops
working when that profile is turned off or deleted, and goes when an admin
resets its password or it stops being an admin. It can't make or revoke keys,
change passwords, add, change or remove people, change the connections (where
saved keys are sent), or upload, restore or delete backups: those need signing
in.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .db import note_quietly
from .models import ApiKey, User, utcnow

HEADER = "X-Api-Key"
PREFIX = "vault_"
# last_used_at is written at most this often per key.
NOTE_USE_EVERY = timedelta(minutes=5)


def new_key() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def make(db: Session, user: User, name: str) -> tuple[ApiKey, str]:
    key = new_key()
    row = ApiKey(user_id=user.id, name=name, prefix=key[: len(PREFIX) + 4], key_hash=digest(key))
    db.add(row)
    db.commit()
    return row, key


def revoke_all(db: Session, user: User) -> int:
    """Every key of this profile stops working. Doesn't commit. Returns how many."""
    return db.execute(delete(ApiKey).where(ApiKey.user_id == user.id)).rowcount or 0


def user_for(db: Session, key: str) -> User | None:
    """The profile a key acts as, or None for an unknown key or a profile
    that is turned off."""
    if not key.startswith(PREFIX) or len(key) > 200:
        return None
    row = db.scalar(select(ApiKey).where(ApiKey.key_hash == digest(key)))
    if row is None:
        return None
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    now = utcnow()
    last = row.last_used_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=now.tzinfo)
    if last is None or now - last > NOTE_USE_EVERY:
        # Never holds up the request: skipped while the database is busy.
        note_quietly(db, update(ApiKey).where(ApiKey.id == row.id).values(last_used_at=now))
    return user
