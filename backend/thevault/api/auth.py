"""Sign-in: first-run setup, sign in and out, and changing your own password."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import setup_code
from ..auth import (
    clear_session_cookie,
    client_ip,
    is_home_address,
    session_user,
    set_session_cookie,
    user_from_request,
)
from ..config import settings
from ..db import get_session
from ..models import ROLE_ADMIN, User, utcnow
from ..passwords import hash_password, password_problem, verify_password
from ..services import events
from ..words import tr, tr_n
from .common import clean_username, user_out, username_key

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class SetupForm(Credentials):
    # The one-time code from the server's log (or setup-code.txt in its data folder).
    setup_code: str = Field(default="", max_length=64)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


def _throttle(request: Request):
    return request.app.state.login_throttle


def _locked(request: Request) -> None:
    wait = _throttle(request).retry_after(client_ip(request))
    if wait:
        minutes = max(1, (wait + 59) // 60)
        raise HTTPException(
            status_code=429,
            detail=tr_n(
                minutes,
                "Too many wrong passwords. Try again in {n} minute.",
                "Too many wrong passwords. Try again in {n} minutes.",
            ),
            headers={"Retry-After": str(wait)},
        )


def _user_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0


@router.get("/status")
def status(request: Request, db: Session = Depends(get_session)) -> dict:
    user = user_from_request(request, db)
    return {"setup_needed": _user_count(db) == 0, "user": user_out(user) if user else None}


@router.post("/setup")
def setup(body: SetupForm, request: Request, response: Response, db: Session = Depends(get_session)) -> dict:
    """Create the first admin. Only works while there are no profiles, with
    the one-time setup code from the server's log, and only from the home
    network unless THEVAULT_ALLOW_REMOTE_SETUP is on. A wrong code counts
    like a wrong password."""
    if _user_count(db):
        raise HTTPException(status_code=409, detail=tr("Setup is already done. Please sign in."))
    _locked(request)
    ip = client_ip(request)
    if not settings.allow_remote_setup and not is_home_address(ip):
        raise HTTPException(
            status_code=403, detail=tr("The first admin can only be made from your home network.")
        )
    if not setup_code.matches(body.setup_code):
        if setup_code.current() is None:
            setup_code.announce()  # the file was deleted, or the database emptied while running
        _throttle(request).failed(ip)
        log.warning("Wrong setup code from %s", ip)
        raise HTTPException(
            status_code=403,
            detail=tr(
                "That setup code isn't right. It's in The Vault's log, and in setup-code.txt "
                "in its data folder."
            ),
        )
    name = clean_username(body.username)
    problem = password_problem(body.password, name)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    user = User(
        username=name,
        username_key=username_key(name),
        password_hash=hash_password(body.password),
        role=ROLE_ADMIN,
        last_login_at=utcnow(),
        password_changed_at=utcnow(),
    )
    db.add(user)
    db.flush()
    events.record(db, "setup.admin", by=user)
    db.commit()
    setup_code.clear()
    _throttle(request).succeeded(ip)
    log.info("First admin created from %s", ip)
    set_session_cookie(response, request, db, user)
    return {"setup_needed": False, "user": user_out(user)}


@router.post("/login")
def login(
    body: Credentials, request: Request, response: Response, db: Session = Depends(get_session)
) -> dict:
    _locked(request)
    ip = client_ip(request)
    user = db.scalar(select(User).where(User.username_key == username_key(body.username)))
    ok = verify_password(body.password, user.password_hash if user else None)
    if not ok or user is None or not user.is_active:
        _throttle(request).failed(ip)
        # Reviewed: logs the address only, never the name or password typed.
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        log.warning("Wrong user name or password from %s", ip)
        raise HTTPException(status_code=401, detail=tr("Wrong user name or password."))
    _throttle(request).succeeded(ip)
    user.last_login_at = utcnow()
    db.commit()
    set_session_cookie(response, request, db, user)
    return {"user": user_out(user)}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    clear_session_cookie(response, request)
    return {"ok": True}


@router.post("/password")
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    user: User = Depends(session_user),
    db: Session = Depends(get_session),
) -> dict:
    """Change your own password. Signs out your other sessions."""
    _locked(request)
    if not verify_password(body.current_password, user.password_hash):
        _throttle(request).failed(client_ip(request))
        raise HTTPException(status_code=400, detail=tr("Your current password isn't right."))
    problem = password_problem(body.new_password, user.username)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    if body.new_password == body.current_password:
        raise HTTPException(status_code=422, detail=tr("Pick a password different from the current one."))
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.session_epoch += 1
    user.password_changed_at = utcnow()
    events.record(db, "account.password", by=user)
    db.commit()
    log.info("Profile %s changed its password", user.id)
    set_session_cookie(response, request, db, user)
    return {"user": user_out(user)}
