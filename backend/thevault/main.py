from __future__ import annotations

import argparse
import logging
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from . import __version__, logbuffer, setup_code
from .api import auth as auth_api
from .api import catalog as catalog_api
from .api import connections as connections_api
from .api import credits as credits_api
from .api import data as data_api
from .api import games as games_api
from .api import marks as marks_api
from .api import pictures as pictures_api
from .api import search as search_api
from .api import settings as settings_api
from .api import system as system_api
from .api import users as users_api
from .api.common import username_key
from .auth import current_user, wide_proxy_ranges
from .config import settings
from .db import SessionLocal, init_db
from .login_throttle import LoginThrottle
from .models import User
from .passwords import hash_password
from .privileges import drop_root
from .services import runner

log = logging.getLogger("thevault")
STATIC_DIR = Path(__file__).parent / "static"

# Everything the pages load comes from this server: pictures from other
# sites are fetched and saved here first, so nothing outside is needed.
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'; "
    "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)

# No request body is read past this. Every request The Vault takes is a few
# KB at most (the biggest is a settings form); without a limit anyone who
# can reach the server, signed in or not, could send one of any size and it
# would be kept in memory. Bigger ones get 413.
MAX_BODY = 1024 * 1024

WIDE_PROXIES = (
    "THEVAULT_TRUSTED_PROXIES trusts %s (%s addresses): anything connecting from there "
    "can choose the visitor address The Vault sees. Set it to your reverse proxy's own "
    "address instead."
)

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _cross_site_change(request: Request) -> bool:
    """A change to the API sent by a page of another site with the browser's
    sign-in cookie. Another address under the same parent domain counts
    (the other apps on the same server name are "same-site"), since
    SameSite=Lax cookies go with those. The browser says where a request
    came from in Sec-Fetch-Site; its own page says same-origin. Clients
    that send no Sec-Fetch-Site (scripts) pass."""
    if request.method not in UNSAFE_METHODS or not request.url.path.startswith("/api/"):
        return False
    return request.headers.get("sec-fetch-site") in ("cross-site", "same-site")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logbuffer.install(settings.data_dir)
    init_db()
    _first_start_notes()
    runner.mark_interrupted()
    if settings.background_jobs:
        runner.start_schedule()
    log.info("The Vault %s started", __version__)
    yield
    runner.stop_schedule()


def _first_start_notes() -> None:
    for entry, count in wide_proxy_ranges(settings.trusted_proxies):
        # Reviewed: entry is an address range from THEVAULT_TRUSTED_PROXIES (such as
        # 10.0.0.0/8) and count how many addresses it covers. Neither is a password,
        # key or token; the server's owner is told so they can narrow the setting.
        # codeql[py/clear-text-logging-sensitive-data]
        log.warning(WIDE_PROXIES, entry, count)
    with SessionLocal() as db:
        if not db.scalar(select(func.count()).select_from(User)):
            setup_code.announce()


def create_app() -> FastAPI:
    # FastAPI's own API pages are off: they'd answer before sign-in. The
    # description is served below to signed-in profiles only.
    app = FastAPI(
        title="The Vault",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        max_body_size=MAX_BODY,
    )
    app.state.login_throttle = LoginThrottle()

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if _cross_site_change(request):
            response = JSONResponse(
                {
                    "detail": "That change came from another site, so it was refused. Make it on The Vault's own page."
                },
                status_code=403,
            )
        else:
            response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    for module in (
        auth_api,
        users_api,
        settings_api,
        connections_api,
        credits_api,
        catalog_api,
        games_api,
        search_api,
        marks_api,
        data_api,
        pictures_api,
        system_api,
    ):
        app.include_router(module.router, prefix="/api")

    @app.get("/openapi.json", include_in_schema=False)
    def api_description(_: User = Depends(current_user)) -> JSONResponse:
        return JSONResponse(app.openapi())

    # The usual addresses of the API pages lead to the description. The pages
    # themselves would load their scripts from another site, which the
    # Content-Security-Policy refuses.
    @app.get("/docs", include_in_schema=False)
    @app.get("/redoc", include_in_schema=False)
    def api_pages(_: User = Depends(current_user)) -> RedirectResponse:
        return RedirectResponse("/openapi.json")

    _mount_web_ui(app)
    return app


def _mount_web_ui(app: FastAPI) -> None:
    """Serve the built React app, with every non-API path falling back to
    index.html so the browser's router handles it."""
    index = STATIC_DIR / "index.html"
    if not index.is_file():
        return
    assets = STATIC_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    root = STATIC_DIR.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web_ui(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        if path:
            # Reviewed: only a file inside STATIC_DIR is served; the check below refuses anything else.
            # codeql[py/path-injection]
            candidate = (STATIC_DIR / path).resolve()
            # codeql[py/path-injection]
            if candidate.is_file() and root in candidate.parents:
                # codeql[py/path-injection]
                return FileResponse(candidate)
        return FileResponse(index)


def asgi_app(trusted_proxies: str | None = None):
    """The app as the server runs it. X-Forwarded-For and X-Forwarded-Proto
    are believed only from THEVAULT_TRUSTED_PROXIES; from anyone else they
    are ignored, so a visitor can't claim a home address."""
    trusted = settings.trusted_proxies if trusted_proxies is None else trusted_proxies
    return ProxyHeadersMiddleware(create_app(), trusted_hosts=trusted)


def reset_password(username: str) -> int:
    """Recovery from the host: give a profile a temporary password it must
    change at its next sign-in. Prints the temporary password."""
    init_db()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username_key == username_key(username)))
        if user is None:
            print(f"No profile named {username!r}.", file=sys.stderr)
            return 1
        temp = secrets.token_urlsafe(12)
        user.password_hash = hash_password(temp)
        user.must_change_password = True
        user.is_active = True
        user.session_epoch += 1
        db.commit()
    print(f"Temporary password for {username}: {temp}")
    print("It has to be changed at the next sign-in.")
    return 0


def run() -> None:
    parser = argparse.ArgumentParser(prog="thevault", description="The Vault server")
    sub = parser.add_subparsers(dest="command")
    rp = sub.add_parser("reset-password", help="Give a profile a temporary password")
    rp.add_argument("username")
    args = parser.parse_args()
    drop_root(settings.data_dir)
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    if args.command == "reset-password":
        sys.exit(reset_password(args.username))

    import uvicorn

    uvicorn.run(
        asgi_app(),
        host=settings.host,
        port=settings.port,
        proxy_headers=False,  # asgi_app() already reads them, from trusted proxies only
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    run()
