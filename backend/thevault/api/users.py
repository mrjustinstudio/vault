"""Users, for admins: make them, change their role, turn them off, reset
a forgotten password, remove them."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import apikeys, sessions
from ..auth import require_admin, require_signed_in_admin
from ..db import get_session
from ..models import ROLE_ADMIN, User
from ..passwords import hash_password, password_problem
from ..services import events, requesting
from ..words import tr
from .bounds import IdPath
from .common import clean_username, user_out, username_key

log = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])

Role = Literal["admin", "user"]


class UserCreate(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    display_name: str | None = Field(default=None, max_length=128)
    role: Role = "user"
    # The first password comes from the admin, so by default the person
    # picks their own at their first sign-in.
    must_change_password: bool = True


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=128)
    role: Role | None = None
    is_active: bool | None = None
    # The Requestarr profile to link to; empty unlinks.
    requestarr_name: str | None = Field(default=None, max_length=64)


class PasswordReset(BaseModel):
    password: str = Field(max_length=256)


def _get(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=tr("No such user."))
    return user


def _other_active_admins(db: Session, user_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == ROLE_ADMIN, User.is_active.is_(True), User.id != user_id)
        )
        or 0
    )


@router.get("")
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_session)) -> list[dict]:
    return [user_out(u) for u in db.scalars(select(User).order_by(User.username_key)).all()]


@router.post("", status_code=201)
def create_user(
    body: UserCreate, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> dict:
    name = clean_username(body.username)
    if db.scalar(select(User).where(User.username_key == username_key(name))):
        raise HTTPException(status_code=409, detail=tr("That user name is taken."))
    problem = password_problem(body.password, name)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    user = User(
        username=name,
        username_key=username_key(name),
        display_name=(body.display_name or "").strip() or None,
        password_hash=hash_password(body.password),
        role=body.role,
        must_change_password=body.must_change_password,
    )
    db.add(user)
    db.flush()
    events.record(db, "user.add", by=admin, target_user=user)
    db.commit()
    log.info("Profile %s (%s) created by profile %s", user.id, user.role, admin.id)
    return user_out(user)


def _requestarr_link(name: str | None) -> tuple[str | None, str | None]:
    """Check a Requestarr profile name before linking to it. Returns
    Requestarr's own spelling and its user_ref; unchecked (and pinned on
    first use) when Requestarr isn't set up yet."""
    name = " ".join((name or "").split())
    if not name or not requesting.configured():
        return name or None, None
    try:
        found = requesting.lookup(name)
    except requesting.Problem as e:
        raise HTTPException(
            status_code=502, detail=tr("{problem} Nothing was changed.", problem=str(e))
        ) from e
    if found is None:
        raise HTTPException(status_code=422, detail=tr("Requestarr has no profile named {name}.", name=name))
    return found


@router.get("/{user_id}")
def get_user(user_id: IdPath, _: User = Depends(require_admin), db: Session = Depends(get_session)) -> dict:
    return user_out(_get(db, user_id))


@router.patch("/{user_id}")
def update_user(
    user_id: IdPath,
    body: UserUpdate,
    admin: User = Depends(require_signed_in_admin),
    db: Session = Depends(get_session),
) -> dict:
    user = _get(db, user_id)
    fields = body.model_fields_set
    losing_admin = ("role" in fields and body.role != ROLE_ADMIN and user.role == ROLE_ADMIN) or (
        "is_active" in fields and body.is_active is False and user.role == ROLE_ADMIN
    )
    if "is_active" in fields and body.is_active is False and user.id == admin.id:
        raise HTTPException(status_code=409, detail=tr("You can't turn yourself off."))
    if losing_admin and user.is_active and _other_active_admins(db, user.id) == 0:
        raise HTTPException(status_code=409, detail=tr("There has to be at least one admin."))
    if "display_name" in fields:
        user.display_name = (body.display_name or "").strip() or None
    if "role" in fields and body.role and body.role != user.role:
        if user.role == ROLE_ADMIN:
            # Keys are an admin's: they don't go on working as a member.
            apikeys.revoke_all(db, user)
        user.role = body.role
        events.record(
            db, "user.make_admin" if body.role == ROLE_ADMIN else "user.make_user", by=admin, target_user=user
        )
    if "requestarr_name" in fields:
        was = user.requestarr_name
        user.requestarr_name, user.requestarr_ref = _requestarr_link(body.requestarr_name)
        if user.requestarr_name != was:
            events.record(
                db, "user.link" if user.requestarr_name else "user.unlink", by=admin, target_user=user
            )
    if "is_active" in fields and body.is_active is not None and body.is_active != user.is_active:
        if not body.is_active:
            sessions.end_everywhere(db, user)  # signs them out now
        user.is_active = body.is_active
        events.record(db, "user.turn_on" if body.is_active else "user.turn_off", by=admin, target_user=user)
    db.commit()
    return user_out(user)


@router.post("/{user_id}/password")
def reset_password(
    user_id: IdPath,
    body: PasswordReset,
    admin: User = Depends(require_signed_in_admin),
    db: Session = Depends(get_session),
) -> dict:
    """Give a profile a new password (for someone who forgot theirs). They
    choose their own at their next sign-in, are signed out everywhere, and
    their API keys stop working."""
    user = _get(db, user_id)
    problem = password_problem(body.password, user.username)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    user.password_hash = hash_password(body.password)
    user.must_change_password = user.id != admin.id
    sessions.end_everywhere(db, user)
    # A reset is for a forgotten or lost password: keys made with it go too.
    apikeys.revoke_all(db, user)
    events.record(db, "user.reset_password", by=admin, target_user=user)
    db.commit()
    # Reviewed: logs two row numbers, never the password.
    # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
    log.info("Password of profile %s reset by profile %s", user.id, admin.id)
    return user_out(user)


@router.delete("/{user_id}", status_code=204)
def delete_user(
    user_id: IdPath, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> None:
    user = _get(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail=tr("You can't remove yourself."))
    if user.role == ROLE_ADMIN and user.is_active and _other_active_admins(db, user.id) == 0:
        raise HTTPException(status_code=409, detail=tr("There has to be at least one admin."))
    events.forget(db, user.id)
    db.delete(user)
    events.record(db, "user.remove", by=admin)
    db.commit()
    log.info("Profile %s removed by profile %s", user_id, admin.id)
