"""IGDB, through the Twitch app the owner made (dev.twitch.tv).

Twitch gives a sign-in that lasts about 60 days for a Client ID and secret.
It's kept in memory only, never saved or logged, and the secret travels in
the body of the sign-in request, never in an address, so no log line can
hold it. IGDB allows 4 requests a second, so requests are spaced out.

Pictures come from IGDB's image server, which needs no sign-in. Only the
sizes The Vault uses can be fetched, and only by image id.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator

import httpx

from .. import __version__, connections
from ..words import keep, tr
from . import http as net

log = logging.getLogger(__name__)

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API = "https://api.igdb.com/v4"
IMAGES = "https://images.igdb.com/igdb/image/upload"
GAP_SECONDS = 0.26  # IGDB allows 4 requests a second
PAGE = 500  # IGDB's largest page
MAX_PICTURE_BYTES = 4_000_000

NOT_SET = keep(
    "Paste your Twitch app's Client ID and secret on Settings > Connections > IGDB (Twitch) first."
)
KEY_REFUSED = keep(
    "Twitch turned the Client ID and secret down. Check both at dev.twitch.tv, then paste them "
    "again on Settings > Connections."
)

# Client ID -> (sign-in, when it runs out). Memory only.
_signins: dict[str, tuple[str, float]] = {}
_pace_lock = threading.Lock()
_last_request = 0.0


class Refused(Exception):
    """Twitch or IGDB said no to the Client ID and secret."""


class BadQuery(Exception):
    """IGDB didn't understand a query (a field it no longer has, say)."""


def _client() -> httpx.Client:
    # Not the shared client: that one carries the Wikimedia contact, which
    # IGDB has no need for.
    return httpx.Client(
        headers={"User-Agent": f"TheVault/{__version__} ({net.ABOUT})", "Accept": "application/json"},
        timeout=net.TIMEOUT,
        transport=net.TRANSPORT,
    )


def _pace() -> None:
    global _last_request
    with _pace_lock:
        wait = GAP_SECONDS - (time.monotonic() - _last_request)
        if wait > 0:
            net.sleep(wait)
        _last_request = time.monotonic()


def _said(r: httpx.Response) -> str:
    """IGDB's own words about a refused query, on one line."""
    try:
        body = r.json()
    except (ValueError, RecursionError):
        return _one_line(r.text) or f"IGDB answered {r.status_code}"
    items = body if isinstance(body, list) else [body]
    parts = []
    for item in items:
        if isinstance(item, dict):
            parts.append(" ".join(str(item.get(k, "")) for k in ("title", "cause") if item.get(k)))
    return _one_line("; ".join(p for p in parts if p)) or f"IGDB answered {r.status_code}"


def _one_line(text: str) -> str:
    """At most 300 characters, with no line breaks or other control
    characters (so it can't start a made-up line in the log)."""
    return " ".join("".join(c if c.isprintable() else " " for c in text[:2000]).split())[:300]


def forget_signins() -> None:
    """Drop every sign-in (tests, and when the key changes)."""
    _signins.clear()


class Igdb:
    """IGDB with one Twitch app. Use as a context manager."""

    def __init__(self, app: connections.TwitchApp | None = None) -> None:
        self.app = app or connections.igdb()
        if not self.app.ready:
            raise Refused(tr(NOT_SET))
        self.http = _client()

    def __enter__(self) -> Igdb:
        return self

    def __exit__(self, *exc) -> None:
        self.http.close()

    # ---- sign-in ----

    def _sign_in(self, fresh: bool = False) -> str:
        now = time.time()
        held = _signins.get(self.app.client_id)
        if held and not fresh and held[1] - 300 > now:
            return held[0]
        try:
            r = self.http.post(
                TOKEN_URL,
                data={
                    "client_id": self.app.client_id,
                    "client_secret": self.app.secret,
                    "grant_type": "client_credentials",
                },
            )
        except httpx.HTTPError as e:
            raise net.SourceError(f"id.twitch.tv couldn't be reached ({type(e).__name__})") from e
        if r.status_code in (400, 401, 403):
            raise Refused(tr(KEY_REFUSED))
        if r.status_code >= 300:
            raise net.SourceError(f"id.twitch.tv answered {r.status_code}")
        try:
            body = r.json()
        except (ValueError, RecursionError) as e:
            raise net.SourceError("id.twitch.tv sent something that isn't JSON") from e
        signin = body.get("access_token") if isinstance(body, dict) else None
        if not isinstance(signin, str) or not signin:
            raise net.SourceError("id.twitch.tv sent no sign-in")
        try:
            lasts = float(body.get("expires_in") or 3600)
        except (TypeError, ValueError):
            lasts = 3600.0
        _signins[self.app.client_id] = (signin, now + lasts)
        return signin

    # ---- queries ----

    def query(self, endpoint: str, body: str) -> list[dict]:
        """One query in IGDB's language. Raises Refused, BadQuery or net.SourceError."""
        url = f"{API}/{endpoint}"
        signed_again = False
        last = ""
        attempt = 0
        while attempt < net.MAX_TRIES:
            signin = self._sign_in(fresh=signed_again)
            _pace()
            try:
                r = self.http.post(
                    url,
                    content=body.encode(),
                    headers={
                        "Client-ID": self.app.client_id,
                        "Authorization": f"Bearer {signin}",
                        "Content-Type": "text/plain",
                    },
                )
            except httpx.HTTPError as e:
                last = f"api.igdb.com couldn't be reached ({type(e).__name__})"
                net.sleep(min(60.0, 5.0 * 2**attempt))
                attempt += 1
                continue
            if r.status_code == 401 and not signed_again:
                # The sign-in ran out early; get a new one once.
                signed_again = True
                continue
            if r.status_code in (401, 403):
                raise Refused(tr(KEY_REFUSED))
            if r.status_code == 400:
                raise BadQuery(_said(r))
            if r.status_code == 429 or r.status_code >= 500:
                last = f"api.igdb.com answered {r.status_code}"
                net.sleep(min(60.0, 2.0 * 2**attempt))
                attempt += 1
                continue
            if r.status_code >= 300:
                raise net.SourceError(f"api.igdb.com answered {r.status_code}")
            try:
                rows = r.json()
            except (ValueError, RecursionError) as e:
                raise net.SourceError("api.igdb.com sent something that isn't JSON") from e
            if not isinstance(rows, list):
                raise net.SourceError("api.igdb.com sent something unexpected")
            return [row for row in rows if isinstance(row, dict)]
        raise net.SourceError(f"{last}, {net.MAX_TRIES} tries")

    def every(self, endpoint: str, fields: str, where: str | None = None) -> Iterator[list[dict]]:
        """Every row a query finds, a page at a time, in IGDB id order."""
        after = 0
        while True:
            cond = f"id > {after}" + (f" & {where}" if where else "")
            rows = self.query(endpoint, f"fields {fields}; where {cond}; sort id asc; limit {PAGE};")
            if rows:
                yield rows
            if len(rows) < PAGE:
                return
            after = max(int(row.get("id") or 0) for row in rows)

    def check(self) -> str:
        """Sign in afresh and ask one small question. Returns a line for the page."""
        self._sign_in(fresh=True)
        self.query("platforms", "fields id; limit 1;")
        return tr("Twitch took the Client ID and secret, and IGDB answered.")


def check(client_id: str, secret: str) -> str:
    """Try a Client ID and secret before they're saved."""
    app = connections.TwitchApp(client_id, secret, "page", "page")
    with Igdb(app) as igdb:
        return igdb.check()


# ---- pictures ----


def picture_url(size: str, image_id: str) -> str:
    return f"{IMAGES}/t_{size}/{image_id}.jpg"


def download_picture(size: str, image_id: str) -> bytes:
    """One picture from IGDB's image server. Raises net.SourceError."""
    url = picture_url(size, image_id)
    with _client() as http:
        try:
            with http.stream("GET", url, follow_redirects=True) as r:
                if r.status_code != 200:
                    raise net.SourceError(f"images.igdb.com answered {r.status_code}")
                kind = r.headers.get("content-type", "")
                if not kind.startswith("image/"):
                    raise net.SourceError("images.igdb.com sent something that isn't a picture")
                data = bytearray()
                for chunk in r.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_PICTURE_BYTES:
                        raise net.SourceError("images.igdb.com sent a picture that's too big")
                return bytes(data)
        except httpx.HTTPError as e:
            raise net.SourceError(f"images.igdb.com couldn't be reached ({type(e).__name__})") from e


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
