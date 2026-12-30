"""Settings > API, for admins: make and revoke API keys (apikeys.py).

A new key is in the answer to POST once and never again. Making and
revoking keys needs signing in; a key can't do it.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import apikeys
from ..auth import require_admin, require_signed_in_admin
from ..db import get_session
from ..models import ApiKey, User
from ..services import events
from ..words import tr
from .bounds import IdPath

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api-keys", tags=["api keys"])


def _stamp(value: datetime | None) -> str | None:
    """SQLite hands back times without a zone; they are UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


def _out(row: ApiKey, owner: User | None) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "prefix": row.prefix,
        "made_by": owner.username if owner else None,
        "created_at": _stamp(row.created_at),
        "last_used_at": _stamp(row.last_used_at),
    }


@router.get("")
def list_keys(_: User = Depends(require_admin), db: Session = Depends(get_session)) -> dict:
    rows = db.execute(select(ApiKey, User).join(User, User.id == ApiKey.user_id).order_by(ApiKey.id)).all()
    return {"keys": [_out(k, u) for k, u in rows], "header": apikeys.HEADER}


class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)


@router.post("", status_code=201)
def make_key(
    body: KeyCreate, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail=tr("Give the key a name, such as what will use it."))
    row, key = apikeys.make(db, admin, name)
    events.record(db, "key.add", by=admin, target=name)
    db.commit()
    # Reviewed: logs two row numbers, never the key.
    # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
    log.info("API key %s made by profile %s", row.id, admin.id)
    return {**_out(row, admin), "key": key}


@router.delete("/{key_id}", status_code=204)
def revoke_key(
    key_id: IdPath, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> None:
    row = db.get(ApiKey, key_id)
    if row is None:
        raise HTTPException(status_code=404, detail=tr("No such key."))
    db.delete(row)
    events.record(db, "key.remove", by=admin, target=row.name)
    db.commit()
    # Reviewed: logs two row numbers, never the key.
    # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
    log.info("API key %s revoked by profile %s", key_id, admin.id)
