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


# Headers that described the answer as it was sent, not as read.
_AS_SENT = frozenset({"content-encoding", "content-length", "transfer-encoding"})


def _capped(http: httpx.Client, method: str, url: str, max_bytes: int, **kwargs) -> httpx.Response:
    """The answer read a piece at a time and refused past ``max_bytes``,
    without following redirects: for a file at an address another site gave."""
    r = http.send(http.build_request(method, url, **kwargs), stream=True, follow_redirects=False)
    try:
        data = bytearray()
        for chunk in r.iter_bytes():
            data += chunk
            if len(data) > max_bytes:
                raise SourceError(f"{httpx.URL(url).host} sent a file that's too big")
        headers = [(k, v) for k, v in r.headers.items() if k.lower() not in _AS_SENT]
        return httpx.Response(r.status_code, headers=headers, content=bytes(data), request=r.request)
    finally:
        r.close()


def request(
    http: httpx.Client, method: str, url: str, *, max_bytes: int | None = None, **kwargs
) -> httpx.Response:
    """A request with retries on 429/5xx and network errors. Raises SourceError.
    With ``max_bytes``, an answer longer than that is refused as it arrives."""
    host = httpx.URL(url).host
    last = ""
    for attempt in range(MAX_TRIES):
        try:
            if max_bytes is None:
                r = http.request(method, url, **kwargs)
            else:
                r = _capped(http, method, url, max_bytes, **kwargs)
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
