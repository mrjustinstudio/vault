"""Sign-in: first-run setup, sign in and out, the places you are signed in,
and changing your own password. Signing out ends the sign-in on the server;
signing out everywhere and a new password end them all."""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi import status as http_status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import sessions, setup_code
from ..auth import (
    bearer_token,
    browser_label,
    clear_session_cookie,
    client_ip,
    is_home_address,
    request_token,
    session_user,
    set_session_cookie,
    user_from_request,
)
from ..config import settings
from ..db import get_session
from ..models import ROLE_ADMIN, SignIn, User, utcnow
from ..passwords import hash_password, password_problem, verify_password
from ..services import events
from ..words import tr, tr_n
from .bounds import IdPath
from .common import clean_username, user_out, username_key

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class SignInForm(Credentials):
    token: bool = Field(
        default=False,
        description="Give a token to send as Authorization: Bearer (the phone app), not a cookie",
    )
    device: str = Field(
        default="",
        max_length=64,
        description='What the sign-in is shown as on My account, such as "The Vault app · Android"',
    )


class SetupForm(Credentials):
    # The one-time code from the server's log (or setup-code.txt in its data folder).
    setup_code: str = Field(default="", max_length=64)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


def _throttle(request: Request):
    return request.app.state.login_throttle


def _home(request: Request) -> bool:
    return is_home_address(client_ip(request))


def _count_try(request: Request) -> None:
    """A password (or setup code) try starts: refused with 429 past the
    limit, else counted as wrong until _right(request)."""
    wait = _throttle(request).begin(client_ip(request), _home(request))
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


def _right(request: Request) -> None:
    _throttle(request).succeeded(client_ip(request), _home(request))


def _wrong(request: Request) -> None:
    _throttle(request).wrong(client_ip(request), _home(request))


def _user_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0


# What a phone's sign-in may be called: letters, digits and a little
# punctuation, nothing that could be read as markup or a link.
_DEVICE = re.compile(r"[^\w .,·()+'-]")


def _device_label(device: str, request: Request) -> str:
    label = " ".join(_DEVICE.sub("", device or "").split())[:40]
    return label or browser_label(request.headers.get("user-agent", ""))


def _phone_sign_in(db: Session, user: User, label: str) -> str:
    return sessions.start(db, user, kind="phone", label=label)


@router.get("/status")
def status(request: Request, db: Session = Depends(get_session)) -> dict:
    """Who is signed in, and whether the first admin still has to be made.
    With the phone app's token, also a fresh token (``token``), good for
    another 30 days: keep it in place of the old one."""
    user = user_from_request(request, db)
    out = {"setup_needed": _user_count(db) == 0, "user": user_out(user) if user else None}
    data = getattr(request.state, "sign_in", None)
    # Only a phone's sign-in is renewed: a browser's runs out 30 days after
    # it signed in, even when its cookie is sent as a token.
    phone = getattr(request.state, "sign_in_kind", None) == "phone"
    if user is not None and data is not None and phone and bearer_token(request) is not None:
        out["token"] = sessions.renew(db, user, data)
    return out


@router.post("/setup")
def setup(body: SetupForm, request: Request, response: Response, db: Session = Depends(get_session)) -> dict:
    """Create the first admin. Only works while there are no profiles, with
    the one-time setup code from the server's log, and only from the home
    network unless THEVAULT_ALLOW_REMOTE_SETUP is on. A wrong code counts
    like a wrong password."""
    if _user_count(db):
        raise HTTPException(status_code=409, detail=tr("Setup is already done. Please sign in."))
    _count_try(request)
    ip = client_ip(request)
    if not settings.allow_remote_setup and not is_home_address(ip):
        raise HTTPException(
            status_code=403, detail=tr("The first admin can only be made from your home network.")
        )
    if not setup_code.matches(body.setup_code):
        if setup_code.current() is None:
            setup_code.announce()  # the file was deleted, or the database emptied while running
        _wrong(request)
        log.warning("Wrong setup code from %s", ip)
        raise HTTPException(
            status_code=403,
            detail=tr(
                "That setup code isn't right. It's in The Vault's log, and in setup-code.txt "
                "in its data folder."
            ),
        )
    _right(request)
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
    log.info("First admin created from %s", ip)
    set_session_cookie(response, request, db, user)
    return {"setup_needed": False, "user": user_out(user)}


@router.post("/login")
def login(body: SignInForm, request: Request, response: Response, db: Session = Depends(get_session)) -> dict:
    """Sign in. Sets the sign-in cookie, or with ``token`` true gives a
    token instead (``token`` in the answer) for the phone app to send as
    Authorization: Bearer. A few wrong passwords from one address slow
    further tries down."""
    _count_try(request)
    ip = client_ip(request)
    user = db.scalar(select(User).where(User.username_key == username_key(body.username)))
    ok = verify_password(body.password, user.password_hash if user else None)
    if not ok or user is None or not user.is_active:
        _wrong(request)
        # Reviewed: logs the address only, never the name or password typed.
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        log.warning("Wrong user name or password from %s", ip)
        raise HTTPException(status_code=401, detail=tr("Wrong user name or password."))
    _right(request)
    user.last_login_at = utcnow()
    db.commit()
    if body.token:
        return {
            "user": user_out(user),
            "token": _phone_sign_in(db, user, _device_label(body.device, request)),
        }
    set_session_cookie(response, request, db, user)
    return {"user": user_out(user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_session)) -> dict:
    """Signs this browser (or phone) out, and ends its sign-in on the server,
    so a copy of the cookie or token stops working too."""
    sessions.end(db, sessions.read_token(db, request_token(request)))
    db.commit()
    clear_session_cookie(response, request)
    return {"ok": True}


@router.post("/logout-everywhere")
def logout_everywhere(
    request: Request,
    response: Response,
    user: User = Depends(session_user),
    db: Session = Depends(get_session),
) -> dict:
    """Signs you out on every browser and phone, this one too, without
    changing your password."""
    sessions.end_everywhere(db, user)
    events.record(db, "account.sign_out_everywhere", by=user)
    db.commit()
    log.info("Profile %s signed out everywhere", user.id)
    clear_session_cookie(response, request)
    return {"ok": True}


@router.get("/sign-ins")
def sign_ins(
    request: Request, user: User = Depends(session_user), db: Session = Depends(get_session)
) -> dict:
    """Where you are signed in, the one most lately used first. Only the
    browser and system are kept, never an address."""
    current = getattr(request.state, "sign_in_id", None)
    rows = db.scalars(
        select(SignIn).where(SignIn.user_id == user.id).order_by(SignIn.last_seen_at.desc(), SignIn.id.desc())
    ).all()
    return {
        "sign_ins": [
            {
                "id": r.id,
                "kind": r.kind,
                "label": r.label,
                "created_at": sessions.aware(r.created_at).isoformat(),
                "last_seen_at": sessions.aware(r.last_seen_at).isoformat(),
                "current": r.id == current,
            }
            for r in rows
        ]
    }


@router.delete("/sign-ins/{sign_in_id}", status_code=http_status.HTTP_204_NO_CONTENT)
def end_sign_in(
    sign_in_id: IdPath,
    request: Request,
    response: Response,
    user: User = Depends(session_user),
    db: Session = Depends(get_session),
) -> Response:
    """Signs one place out, such as a lost phone. Signing out this one
    clears its cookie too."""
    row = db.get(SignIn, sign_in_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail=tr("That sign-in has already ended."))
    db.delete(row)
    db.commit()
    done = Response(status_code=http_status.HTTP_204_NO_CONTENT)
    if row.id == getattr(request.state, "sign_in_id", None):
        clear_session_cookie(done, request)
    return done


@router.post("/password")
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    user: User = Depends(session_user),
    db: Session = Depends(get_session),
) -> dict:
    """Change your own password. Signs out your other sessions. From the
    phone app (a token), the answer has the phone's new ``token``."""
    _count_try(request)
    if not verify_password(body.current_password, user.password_hash):
        _wrong(request)
        raise HTTPException(status_code=400, detail=tr("Your current password isn't right."))
    _right(request)
    problem = password_problem(body.new_password, user.username)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    if body.new_password == body.current_password:
        raise HTTPException(status_code=422, detail=tr("Pick a password different from the current one."))
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    # Every other sign-in ends; this browser gets a new one below.
    sessions.end_everywhere(db, user)
    user.password_changed_at = utcnow()
    events.record(db, "account.password", by=user)
    db.commit()
    log.info("Profile %s changed its password", user.id)
    if bearer_token(request) is not None:
        label = _device_label("", request)
        old = getattr(request.state, "sign_in_label", None)
        return {"user": user_out(user), "token": _phone_sign_in(db, user, old if old is not None else label)}
    set_session_cookie(response, request, db, user)
    return {"user": user_out(user)}
