"""Server settings: everyone signed in can read them (pages use them to pick
what to show first); only admins change them."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import server_settings
from ..auth import current_user, require_admin
from ..db import get_session
from ..models import User
from ..services import events

log = logging.getLogger(__name__)
router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    # Only the fields given change.
    first_region: Literal["na", "eu", "jp"] | None = None
    backup_daily: Literal["on", "off"] | None = None
    backup_keep: int | None = Field(default=None, ge=1, le=30)
    update_check: Literal["on", "off"] | None = None


@router.get("")
def read_settings(user: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    """Everyone gets the region shown first; admins get every setting."""
    values = server_settings.read_all(db)
    return values if user.is_admin else {"first_region": values["first_region"]}


@router.put("")
def write_settings(
    body: SettingsUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_session)
) -> dict:
    values = {k: str(v) for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    saved = server_settings.write(db, values)
    if values:
        events.record(db, "settings.save", by=admin, target=", ".join(sorted(values)))
        db.commit()
    log.info("Settings changed by profile %s: %s", admin.id, sorted(values))
    return saved
