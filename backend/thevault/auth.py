"""Who is signed in: the session cookie, the phone app's token
(Authorization: Bearer, the same kind of token as the cookie's) or an API
key (X-Api-Key, see apikeys.py), and the FastAPI dependencies that guard
every API route.

- ``signed_in_user``: any signed-in profile, even one that still has to
  choose its own password (used by the change-password route).
- ``current_user``: a signed-in profile that has chosen its own password.
- ``require_admin``: the same, with the admin role.
- ``session_user`` and ``require_signed_in_admin``: the same as
  ``signed_in_user`` and ``require_admin``, but not with an API key (changing
  passwords, making keys, uploading and restoring backups).
"""

from __future__ import annotations

import ipaddress
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, Response, Security
from fastapi.security import APIKeyCookie, APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import apikeys, sessions, urlbase
from .db import get_session
from .models import User
from .words import tr

COOKIE = "vault_session"

# Named here so the API description lists both ways in.
API_KEY = APIKeyHeader(
    name=apikeys.HEADER,
    auto_error=False,
    scheme_name="ApiKey",
    description="An API key from Settings > API. It acts as the admin who made it.",
)
SESSION = APIKeyCookie(
    name=COOKIE,
    auto_error=False,
    scheme_name="Session",
    description="The session cookie POST /api/auth/login sets.",
)
PHONE = HTTPBearer(
    auto_error=False,
    scheme_name="PhoneToken",
    description=(
        'The token POST /api/auth/login gives with "token": true (the phone app). '
        "GET /api/auth/status gives a fresh one each time; each is good for 30 days."
    ),
)


def client_ip(request: Request) -> str:
    # Behind a trusted reverse proxy, main.asgi_app() has already put the
    # visitor's address here (X-Forwarded-For, believed only from
    # THEVAULT_TRUSTED_PROXIES).
    return request.client.host if request.client else "unknown"


# More addresses than this in one THEVAULT_TRUSTED_PROXIES entry gets a
# warning in the log: a whole Docker range lets any container (or Docker's
# own gateway) speak for any visitor.
WIDE_PROXY_RANGE = 256


def wide_proxy_ranges(value: str) -> list[tuple[str, str]]:
    """The entries of a trusted-proxies setting that cover too many
    addresses, with how many ("every" for "*")."""
    wide = []
    for entry in (part.strip() for part in (value or "").split(",")):
        if entry == "*":
            wide.append((entry, "every"))
            continue
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if network.num_addresses > WIDE_PROXY_RANGE:
            wide.append((entry, f"{network.num_addresses:,}"))
    return wide


def is_home_address(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_private or addr.is_loopback


# The browser and system a sign-in is shown as, from its User-Agent. Only
# these words are kept, never the whole header or an address.
_BROWSERS = (
    ("Edg/", "Edge"),
    ("OPR/", "Opera"),
    ("Firefox/", "Firefox"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("CrOS", "ChromeOS"),
    ("Windows", "Windows"),
    ("Mac OS X", "Mac"),
    ("Linux", "Linux"),
)


def browser_label(user_agent: str) -> str:
    ua = (user_agent or "")[:512]
    browser = next((name for mark, name in _BROWSERS if mark in ua), "")
    system = next((name for mark, name in _SYSTEMS if mark in ua), "")
    return " · ".join(x for x in (browser, system) if x)


def set_session_cookie(response: Response, request: Request, db: Session, user: User) -> None:
    """Starts a new sign-in for this browser and sets its cookie."""
    token = sessions.start(db, user, kind="web", label=browser_label(request.headers.get("user-agent", "")))
    response.set_cookie(
        COOKIE,
        token,
        max_age=sessions.MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path=urlbase.cookie_path(),
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        COOKIE,
        path=urlbase.cookie_path(),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


def bearer_token(request: Request) -> str | None:
    """The phone app's token, when it sent one."""
    value = request.headers.get("authorization")
    if value is None or value[:7].lower() != "bearer ":
        return None
    return value[7:].strip()


def request_token(request: Request) -> str | None:
    """The sign-in token this request came with: the phone's, or else the
    cookie's. A token that's sent is the only one that counts."""
    token = bearer_token(request)
    return token if token is not None else request.cookies.get(COOKIE)


def user_from_request(request: Request, db: Session) -> User | None:
    key = request.headers.get(apikeys.HEADER)
    if key is not None:
        # A key that's sent is the only thing that counts, right or wrong.
        request.state.api_key = True
        return apikeys.user_for(db, key.strip())
    data = sessions.read_token(db, request_token(request))
    if data is None:
        return None
    user = db.get(User, data.user_id)
    if user is None or not user.is_active or user.session_epoch != data.epoch:
        return None
    # Ended on the server (signed out, or signed out everywhere).
    row = sessions.find(db, data)
    if row is None:
        return None
    request.state.sign_in_id = row.id
    request.state.sign_in = data
    request.state.sign_in_label = row.label
    request.state.sign_in_kind = row.kind
    # Before new_epoch, every profile's session number started at 0, so a
    # sign-in kept from a removed profile fit the next one SQLite gave the same
    # id. For those older profiles only, a sign-in from before the profile was
    # made is turned away (to the whole second: one made in the same second
    # can't be told apart). New profiles start at a random number and need no
    # clock, so a server clock set back can't lock them out.
    if user.session_epoch < OLD_EPOCHS and data.issued < _whole_seconds(user.created_at):
        return None
    return user


# Session numbers below this started at 0 (profiles made before new_epoch);
# a random one is this low about once in four trillion.
OLD_EPOCHS = 2**20


def _whole_seconds(when: datetime) -> int:
    # SQLite gives the time back without its zone: it is always UTC.
    return int((when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp())


def signed_in_user(
    request: Request,
    db: Session = Depends(get_session),
    _key: str | None = Security(API_KEY),
    _cookie: str | None = Security(SESSION),
    _phone: HTTPAuthorizationCredentials | None = Security(PHONE),
) -> User:
    user = user_from_request(request, db)
    if user is None:
        if getattr(request.state, "api_key", False):
            raise HTTPException(status_code=401, detail=tr("That API key isn't valid."))
        raise HTTPException(status_code=401, detail=tr("Please sign in."))
    return user


def _no_key(request: Request) -> None:
    if getattr(request.state, "api_key", False):
        raise HTTPException(status_code=403, detail=tr("Sign in to do that: an API key can't."))


def current_user(user: User = Depends(signed_in_user)) -> User:
    if user.must_change_password:
        raise HTTPException(status_code=403, detail=tr("Choose your own password first."))
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail=tr("Only admins can do that."))
    return user


def session_user(request: Request, user: User = Depends(signed_in_user)) -> User:
    _no_key(request)
    return user


def require_signed_in_admin(request: Request, user: User = Depends(require_admin)) -> User:
    _no_key(request)
    return user
