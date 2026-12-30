"""Serving The Vault under a sub-path, like https://example.com/vault.

THEVAULT_URL_BASE names the sub-path ("/vault"); empty, the default, is the
site's root. Every address the server makes (pictures, redirects, the
session cookie, the web page's <base>) starts with it.

A reverse proxy may pass the sub-path on (/vault/api/...) or strip it
(/api/...): both reach the same page. So does the container's own address,
which keeps Docker's health check working whatever the setting.
"""

from __future__ import annotations

import re

from starlette.types import ASGIApp, Receive, Scope, Send

from .config import settings

_ALLOWED = re.compile(r"^(/[A-Za-z0-9._~-]+)+$")


def normalize(value: str | None) -> str:
    """ "vault", "/vault/" and "/vault" all become "/vault"; "" or "/" is the root."""
    text = (value or "").strip().strip("/")
    if not text:
        return ""
    base = "/" + text
    if not _ALLOWED.match(base) or any(part in (".", "..") for part in base.split("/")):
        raise ValueError(
            f"THEVAULT_URL_BASE {value!r} isn't a path: use letters, digits, dots, dashes and "
            "underscores between slashes, like /vault."
        )
    return base


def base() -> str:
    return normalize(settings.url_base)


def link(path: str) -> str:
    """An address on this site, from one that starts at its root ("/api/...")."""
    return base() + path


def cookie_path() -> str:
    return base() or "/"


def route_path(scope: Scope) -> str:
    """The path inside the site, without the sub-path."""
    path = scope["path"]
    root = scope.get("root_path", "")
    if root and (path == root or path.startswith(root + "/")):
        return path[len(root) :] or "/"
    return path


class UrlBase:
    """Puts every request under the sub-path, the way the routes expect: the
    path starts with it and root_path names it."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        prefix = base()
        if not prefix or scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        if path == prefix and scope["type"] == "http":
            # /vault -> /vault/, so the page's own links have the right root.
            query = scope.get("query_string", b"").decode("latin-1")
            location = prefix + "/" + (f"?{query}" if query else "")
            await send(
                {
                    "type": "http.response.start",
                    "status": 308,
                    "headers": [(b"location", location.encode("latin-1")), (b"content-length", b"0")],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return
        scope = dict(scope)
        if not path.startswith(prefix + "/"):
            # The proxy stripped the sub-path, or this is the container's own address.
            scope["path"] = prefix + path
            raw = scope.get("raw_path")
            if raw is not None:
                scope["raw_path"] = prefix.encode("ascii") + raw
        scope["root_path"] = prefix
        await self.app(scope, receive, send)
