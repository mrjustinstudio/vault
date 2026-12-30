"""The one HTTP client every data source uses: a clear User-Agent (Wikimedia
asks for one), timeouts, and a polite wait when a server says "slow down".

The User-Agent follows Wikimedia's format: the app, the contact the owner
set in THEVAULT_CONTACT (its robot policy asks for one), and the library.
Nothing else about the owner goes out. Tests swap the network for a fake
through ``TRANSPORT``.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import httpx

from .. import __version__

log = logging.getLogger(__name__)

ABOUT = "self-hosted game reference site"
TIMEOUT = httpx.Timeout(70.0, connect=15.0)
MAX_TRIES = 4

TRANSPORT: httpx.BaseTransport | None = None
# Tests replace this so retries don't wait.
sleep: Callable[[float], None] = time.sleep


class SourceError(Exception):
    """A source couldn't be reached or answered with something unusable."""


def contact() -> str | None:
    """The owner's contact on one line (Settings > Connections, else
    THEVAULT_CONTACT), or None when it isn't set."""
    from ..connections import contact as saved

    return saved()[0] or None


def user_agent() -> str:
    """'TheVault/0.1.0 (<contact>; self-hosted game reference site) httpx/0.28.1'."""
    about = f"{contact()}; {ABOUT}" if contact() else ABOUT
    return f"TheVault/{__version__} ({about}) httpx/{httpx.__version__}"


def client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": user_agent(), "Accept-Encoding": "gzip"},
        timeout=TIMEOUT,
        follow_redirects=True,
        transport=TRANSPORT,
    )


def _wait_for(response: httpx.Response, attempt: int) -> float:
    raw = response.headers.get("Retry-After", "")
    try:
        return min(120.0, max(1.0, float(raw)))
    except ValueError:
        return min(60.0, 5.0 * 2**attempt)


def request(http: httpx.Client, method: str, url: str, **kwargs) -> httpx.Response:
    """A request with retries on 429/5xx and network errors. Raises SourceError."""
    host = httpx.URL(url).host
    last = ""
    for attempt in range(MAX_TRIES):
        try:
            r = http.request(method, url, **kwargs)
        except httpx.HTTPError as e:
            last = f"{host} couldn't be reached ({type(e).__name__})"
            sleep(min(60.0, 5.0 * 2**attempt))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last = f"{host} answered {r.status_code}"
            wait = _wait_for(r, attempt)
            log.info("%s; waiting %.0f s before trying again", last, wait)
            sleep(wait)
            continue
        if r.status_code == 403 and "robot policy" in r.text:
            raise SourceError(f"{host} turned the request away under Wikimedia's robot policy")
        if r.status_code >= 400:
            raise SourceError(f"{host} answered {r.status_code}")
        return r
    raise SourceError(f"{last} (tried {MAX_TRIES} times)")


def get(http: httpx.Client, url: str, **kwargs) -> httpx.Response:
    return request(http, "GET", url, **kwargs)


def get_json(http: httpx.Client, url: str, method: str = "GET", **kwargs):
    r = request(http, method, url, **kwargs)
    try:
        return r.json()
    except (ValueError, RecursionError) as e:  # RecursionError: nested past what Python reads
        raise SourceError(f"{httpx.URL(url).host} sent something that isn't JSON") from e
