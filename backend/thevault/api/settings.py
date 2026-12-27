"""Server settings: everyone signed in can read them (pages use them to pick
what to show first); only admins change them."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import server_settings
from ..auth import current_user, require_admin
from ..db import get_session
from ..models import User

log = logging.getLogger(__name__)
router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    # Only the fields given change.
    first_region: Literal["na", "eu", "jp"] | None = None


@router.get("")
def read_settings(_: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    return server_settings.read_all(db)


@router.put("")
def write_settings(
    body: SettingsUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_session)
) -> dict:
    values = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    saved = server_settings.write(db, values)
    log.info("Settings changed by profile %s: %s", admin.id, sorted(values))
    return saved
