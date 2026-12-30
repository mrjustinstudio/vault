from __future__ import annotations

import argparse
import logging
import re
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.middleware.gzip import GZipMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from . import (
    __version__,
    apikeys,
    logbuffer,
    migrations,
    problem_page,
    sessions,
    setup_code,
    urlbase,
    web_pages,
    words,
)
from .api import apikeys as apikeys_api
from .api import auth as auth_api
from .api import backups as backups_api
from .api import catalog as catalog_api
from .api import connections as connections_api
from .api import credits as credits_api
from .api import data as data_api
from .api import games as games_api
from .api import imports as imports_api
from .api import lists as lists_api
from .api import marks as marks_api
from .api import me as me_api
from .api import own as own_api
from .api import pictures as pictures_api
from .api import play as play_api
from .api import rate as rate_api
from .api import search as search_api
from .api import settings as settings_api
from .api import suggest as suggest_api
from .api import sync as sync_api
from .api import system as system_api
from .api import users as users_api
from .api.bounds import DB_MAX
from .api.common import username_key
from .auth import current_user, require_admin, require_signed_in_admin, wide_proxy_ranges
from .config import settings
from .db import SessionLocal, get_session, init_db
from .login_throttle import LoginThrottle
from .models import User
from .passwords import hash_password
from .privileges import drop_root
from .services import runner

log = logging.getLogger("thevault")
STATIC_DIR = Path(__file__).parent / "static"

# Everything the pages load comes from this server: pictures from other
# sites are fetched and saved here first, so nothing outside is needed.
# No inline scripts or styles either: React sets styles through the DOM,
# which a CSP allows, and the start-problem page sends its own CSP.
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; "
    "script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'; "
    "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
# API answers are data, never a page: opened in a tab, nothing in one runs.
# (Pictures keep the page's, so a picture opened on its own still shows.)
API_CSP = "default-src 'none'; frame-ancestors 'none'; sandbox"
# Over https, browsers are told to use https here for a year.
HSTS = "max-age=31536000"
# Browser features no page here uses are off. Copying to the clipboard (an
# API key, the Status report) and full screen are only for this site.
# Only names browsers know: an unknown one is logged as a console error.
PERMISSIONS_POLICY = ", ".join(
    [
        *(
            f"{name}=()"
            for name in (
                "accelerometer",
                "autoplay",
                "bluetooth",
                "camera",
                "display-capture",
                "encrypted-media",
                "geolocation",
                "gyroscope",
                "hid",
                "idle-detection",
                "magnetometer",
                "microphone",
                "midi",
                "payment",
                "picture-in-picture",
                "publickey-credentials-get",
                "screen-wake-lock",
                "serial",
                "usb",
                "xr-spatial-tracking",
            )
        ),
        "clipboard-write=(self)",
        "fullscreen=(self)",
    ]
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logbuffer.install(settings.data_dir)
    try:
        init_db()
    except migrations.StartProblem as problem:
        # Stay up and say so on every page (see blocked() below), rather than
        # stopping: a container that restarts would only hit the same wall.
        app.state.blocked = problem
        log.error("%s: %s", problem.title, problem.summary)
        log.error("The Vault %s is showing that on every page until it's fixed", __version__)
        yield
        return
    _first_start_notes()
    _fix_launch_days()
    runner.mark_interrupted()
    if settings.background_jobs:
        runner.start_schedule()
    log.info("The Vault %s started", __version__)
    if urlbase.base():
        log.info("Serving under %s (THEVAULT_URL_BASE)", urlbase.base())
    yield
    runner.stop_schedule()


WIDE_PROXIES = (
    "THEVAULT_TRUSTED_PROXIES trusts %s (%s addresses): anything connecting from there "
    "can choose the visitor address The Vault sees. Set it to your reverse proxy's own "
    "address instead."
)


def _fix_launch_days() -> None:
    """The hand-kept launch days and end dates go on at once after an
    update, not only at the next Wikidata reading. A busy database just
    means next time."""
    from .services import reference

    try:
        with SessionLocal() as db:
            if changed := reference.fix_launch_days(db):
                log.info("Console dates: %s consoles took dates from the built-in tables", changed)
    except Exception:
        log.exception(
            "Couldn't put the built-in console dates on the consoles; trying again at the next start"
        )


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


ADMIN_GUARDS = (require_admin, require_signed_in_admin)


def _needs_admin(dependant) -> bool:
    return any(d.call in ADMIN_GUARDS or _needs_admin(d) for d in dependant.dependencies)


def _whole_number_bounds(node) -> None:
    """Body bounds reach the API description as floats, and DB_MAX as a
    float rounds up past what SQLite holds, so a checker would send a number
    the API refuses. Integer bounds are written back as whole numbers, at most
    DB_MAX; the check itself always used the exact number."""
    if isinstance(node, list):
        for item in node:
            _whole_number_bounds(item)
        return
    if not isinstance(node, dict):
        return
    if node.get("type") == "integer":
        for key in ("minimum", "maximum"):
            if isinstance(node.get(key), float):
                node[key] = max(-DB_MAX, min(DB_MAX, int(node[key])))
    for value in node.values():
        _whole_number_bounds(value)


def _mark_admin_only(app: FastAPI) -> None:
    """Mark each operation only admins may use as x-admin-only in the API
    description, worked out from the route's own guards, so it can't drift.
    The quality checks ask a plain member for each one and expect 403."""
    plain = app.openapi

    def openapi() -> dict:
        first = app.openapi_schema is None
        schema = plain()
        if first:
            # Routers stay nested: each context has the route and its full path.
            for ctx in iter_route_contexts(app.routes):
                route = ctx.original_route
                if isinstance(route, APIRoute) and route.include_in_schema and _needs_admin(route.dependant):
                    for method in set(ctx.methods or ()) - {"HEAD", "OPTIONS"}:
                        schema["paths"][ctx.path_format][method.lower()]["x-admin-only"] = True
            _whole_number_bounds(schema)
        return schema

    app.openapi = openapi


# No request body is read past this, signed in or not: without a limit,
# anyone who can reach the server could send one of any size and it would be
# kept in memory. Bigger ones get 413. Everything but the uploads is a few KB
# (a phone's sync is at most 100 marks); the backup and game-list uploads
# and saving a whole imported list set their own (api/backups.py,
# api/imports.py).
MAX_BODY = 1024 * 1024

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _cross_site_change(request: Request) -> bool:
    """A change to the API sent by a page of another site with the browser's
    sign-in cookie. Another address under the same parent domain counts
    (the other apps on the same server name are "same-site"), since
    SameSite=Lax cookies go with those. The browser says where a request
    came from in Sec-Fetch-Site; its own page says same-origin. An API key
    in a header can't be added by another site's page, so those pass, and
    so do clients that send no Sec-Fetch-Site (scripts, the phone app)."""
    if request.method not in UNSAFE_METHODS or request.headers.get(apikeys.HEADER) is not None:
        return False
    if not urlbase.route_path(request.scope).startswith("/api/"):
        return False
    return request.headers.get("sec-fetch-site") in ("cross-site", "same-site")


async def _odd_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's own 422, less the input it turned down (and its ``ctx``):
    where, what and which kind of problem, nothing more. Repeating the input
    answered 500 for NaN and 1e999 (Python reads them as NaN and infinity,
    which JSON can't hold) and for input nested thousands deep (Python 3.15
    reads it, and writing it back ran out of stack), and it sent back what
    was typed, passwords included. Nothing reads ``input``: the pages and
    the phone app only check that ``detail`` is a list."""
    detail = [
        {
            "loc": [part if isinstance(part, (str, int)) else str(part) for part in error.get("loc", ())],
            "msg": str(error.get("msg", "")),
            "type": str(error.get("type", "")),
        }
        for error in exc.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


def create_app() -> FastAPI:
    # A bad THEVAULT_URL_BASE stops the start here, with a message that says why.
    prefix = urlbase.base()
    # FastAPI's own API pages are off: they'd answer before sign-in. The
    # description is served below to signed-in profiles only.
    app = FastAPI(
        servers=[{"url": prefix}] if prefix else None,
        title="The Vault",
        version=__version__,
        description=(
            "The Vault's own API, the one its web pages use. Sign in with POST /api/auth/login "
            '(a session cookie; with "token": true, a token to send as Authorization: Bearer, '
            "as the phone app does), or send an API key from Settings > API as the X-Api-Key header. "
            "A key acts as the admin who made it, except that it can't make or revoke keys, change "
            "passwords, add, change or remove people, change the connections, or upload, restore or "
            "delete backups. An operation marked x-admin-only answers "
            "403 to a profile that isn't an admin. A request body over 1 MB answers 413; "
            "uploading a backup (2 GB), a game-list file (48 MB) and saving an imported list (16 MB) "
            "have their own, bigger limits. A 422 lists each problem's loc, msg and type; it never "
            "repeats the input it turned down."
        ),
        lifespan=lifespan,
        max_body_size=MAX_BODY,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.login_throttle = LoginThrottle()
    app.state.blocked = None
    app.add_exception_handler(RequestValidationError, _odd_input)

    # Added before security_headers, so it sits inside it and its pages get
    # the same headers.
    @app.middleware("http")
    async def blocked(request: Request, call_next):
        problem = request.app.state.blocked
        if problem is None:
            return await call_next(request)
        path = urlbase.route_path(request.scope)
        if path == "/api/system/health":
            return JSONResponse({"ok": False, "version": __version__}, status_code=503)
        if path.startswith("/api/") or path == "/api":
            # Only the title: anyone can ask, signed in or not. The page and the
            # log say the rest.
            return JSONResponse(
                {"detail": f"{problem.title}. Open The Vault's address in a browser to see what to do."},
                status_code=503,
            )
        return HTMLResponse(
            problem_page.render(problem),
            status_code=503,
            headers={"Content-Security-Policy": problem_page.CSP},
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if _cross_site_change(request):
            response = JSONResponse(
                {
                    "detail": words.tr(
                        "That change came from another site, so it was refused. Make it on The Vault's own page."
                    )
                },
                status_code=403,
            )
        else:
            response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        route = urlbase.route_path(request.scope)
        api = route.startswith("/api/")
        picture = route.startswith("/api/pictures/")
        response.headers.setdefault("Content-Security-Policy", API_CSP if api and not picture else CSP)
        if request.url.scheme == "https":
            response.headers.setdefault("Strict-Transport-Security", HSTS)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        # Everything comes from this server, so the page can be kept apart
        # from other sites' windows and refuse their files.
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Embedder-Policy", "require-corp")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if api:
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
        play_api,
        search_api,
        marks_api,
        data_api,
        pictures_api,
        system_api,
        backups_api,
        apikeys_api,
        me_api,
        imports_api,
        own_api,
        rate_api,
        suggest_api,
        lists_api,
        sync_api,
    ):
        app.include_router(module.router, prefix="/api")

    _mark_admin_only(app)

    @app.get("/openapi.json", include_in_schema=False)
    def api_description(_: User = Depends(current_user)) -> JSONResponse:
        return JSONResponse(app.openapi())

    # The usual addresses of the API pages lead to the description. The pages
    # themselves would load their scripts from another site, which the
    # Content-Security-Policy refuses.
    @app.get("/docs", include_in_schema=False)
    @app.get("/redoc", include_in_schema=False)
    def api_pages(_: User = Depends(current_user)) -> RedirectResponse:
        return RedirectResponse(urlbase.link("/openapi.json"))

    _mount_web_ui(app)
    app.add_middleware(_WebFilesGZip)
    # Replies come in the language the page asked for (Accept-Language).
    app.add_middleware(words.RequestLanguage)
    # Last, so it's the outermost: everything inside sees the sub-path.
    app.add_middleware(urlbase.UrlBase)
    return app


_BASE_TAG = re.compile(r"<base\s[^>]*>", re.IGNORECASE)


def _page(index: Path) -> str:
    """index.html with its <base> set to the site's root, so the page's own
    links (scripts, icons) work under a sub-path and on every page address."""
    html = index.read_text(encoding="utf-8")
    tag = f'<base href="{urlbase.base()}/" />'
    html, found = _BASE_TAG.subn(tag, html, count=1)
    if not found:
        html = html.replace("<head>", f"<head>\n    {tag}", 1)
    return html


class _WebFilesGZip:
    """Compresses the web pages and their scripts and styles (the main script
    shrinks to about a third), for a browser that asks for it. API answers are
    left alone, so a key or cookie is never compressed beside text a visitor
    chose; pictures are already compressed and Starlette skips them."""

    def __init__(self, app) -> None:
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=1024)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and not urlbase.route_path(scope).startswith("/api/"):
            await self.gzip(scope, receive, send)
        else:
            await self.app(scope, receive, send)


class _CachedAssets(StaticFiles):
    """The built scripts and styles have their content's fingerprint in
    their names, so a browser may keep each one for a year: a new version has
    new names."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def _mount_web_ui(app: FastAPI) -> None:
    """Serve the built React app, with every non-API path falling back to
    index.html so the browser's router handles it."""
    index = STATIC_DIR / "index.html"
    if not index.is_file():
        return
    assets = STATIC_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", _CachedAssets(directory=assets), name="assets")
    root = STATIC_DIR.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web_ui(path: str, request: Request, db: Session = Depends(get_session)) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        # A NUL can't be in a file name (and the check below would fail on it).
        if path and "\x00" not in path:
            # Reviewed: only a file inside STATIC_DIR is served; the check below refuses anything else.
            # codeql[py/path-injection]
            candidate = (STATIC_DIR / path).resolve()
            # codeql[py/path-injection]
            if candidate.is_file() and root in candidate.parents and candidate != index.resolve():
                # codeql[py/path-injection]
                return FileResponse(candidate)
        # The page draws "not found" itself; the status tells browsers and
        # link checkers the same.
        status = 200 if web_pages.page_exists(path, request, db) else 404
        return HTMLResponse(_page(index), status_code=status)


def asgi_app(trusted_proxies: str | None = None):
    """The app as the server runs it. X-Forwarded-For and X-Forwarded-Proto
    are believed only from THEVAULT_TRUSTED_PROXIES; from anyone else they
    are ignored, so a visitor can't claim a home address."""
    trusted = settings.trusted_proxies if trusted_proxies is None else trusted_proxies
    return ProxyHeadersMiddleware(create_app(), trusted_hosts=trusted)


def reset_password(username: str) -> int:
    """Recovery from the host: give a profile a temporary password it must
    change at its next sign-in, sign it out everywhere and end its API keys
    (as Users > Reset password does). Prints the temporary password."""
    try:
        init_db()
    except migrations.StartProblem as problem:
        print(f"{problem.title}. {problem.summary}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username_key == username_key(username)))
        if user is None:
            print(f"No user named {username!r}.", file=sys.stderr)
            return 1
        temp = secrets.token_urlsafe(12)
        user.password_hash = hash_password(temp)
        user.must_change_password = True
        user.is_active = True
        sessions.end_everywhere(db, user)
        apikeys.revoke_all(db, user)
        db.commit()
    print(f"Temporary password for {username}: {temp}")
    print("It has to be changed at the next sign-in.")
    return 0


def run() -> None:
    parser = argparse.ArgumentParser(prog="thevault", description="The Vault server")
    sub = parser.add_subparsers(dest="command")
    rp = sub.add_parser("reset-password", help="Give a user a temporary password")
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
