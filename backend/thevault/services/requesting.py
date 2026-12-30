"""Asking Requestarr for a game when someone presses "I want this".

The Vault sends Requestarr a game request on that person's behalf, through
a service key made in Requestarr's Settings. Requestarr's approvals, limits
and alerts apply as if they had asked there, and Requestarr (not The Vault)
passes approved requests to Arcadarr. The person is the Requestarr profile
an admin linked them to on Users; nobody is linked by name alone, so a
name that happens to match someone else's never sends requests as them.

A game is named by its list title and console, the way Arcadarr's own
"want" works. Nothing here retries a request: a second press only asks
again when the first one didn't go through.
"""

from __future__ import annotations

import logging

import httpx
from sqlalchemy.orm import Session

from .. import __version__, connections
from ..config import settings
from ..models import Console, Game, GameVersion, Mark, User
from ..sources import http as net
from ..words import keep, tr
from .library import UNREACHABLE_AT, title_key

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(15.0, connect=5.0)
MAX_NAMES = 10
NOT_SET = keep(
    "Add Requestarr's address and a service key (made in Requestarr's Settings) on Settings > "
    "Connections, then try again."
)
KEY_REFUSED = keep(
    "Requestarr turned The Vault's key down. An admin can paste a new one on Settings > Connections."
)
UNREACHABLE = keep("Couldn't reach Requestarr just now. Untick and tick “I want this” to try again.")
RELINK = keep(
    "Your Requestarr profile was removed and made again since you were linked. An admin needs to "
    "link you again on Users."
)
NOT_LINKED = keep(
    "You aren't linked to a Requestarr profile yet. Once an admin links you on Users, untick and "
    "tick “I want this” to ask for it."
)


class Problem(Exception):
    """Requestarr couldn't be asked, in words for the page."""


def configured() -> bool:
    return connections.get("requestarr").ready


def profile_name(user: User) -> str | None:
    """The Requestarr profile this person is linked to, or None."""
    return user.requestarr_name or None


def _client(name: str | None, conn: connections.Conn) -> httpx.Client:
    headers = {
        "User-Agent": f"TheVault/{__version__} (asks for games)",
        "X-Api-Key": conn.key,
        "Accept": "application/json",
    }
    if name:
        headers["X-Requestarr-User"] = name
    return httpx.Client(
        base_url=conn.url,
        headers=headers,
        timeout=TIMEOUT,
        transport=net.TRANSPORT,
    )


def _call(
    user: User | None,
    method: str,
    path: str,
    conn: connections.Conn | None = None,
    as_name: str | None = None,
    **kwargs,
) -> httpx.Response:
    conn = conn or connections.get("requestarr")
    if not conn.ready:
        raise Problem(tr(NOT_SET))
    name = as_name or (profile_name(user) if user is not None else None)
    try:
        with _client(name, conn) as http:
            r = http.request(method, path, **kwargs)
    except httpx.HTTPError as e:
        log.info("Requestarr couldn't be reached: %s", type(e).__name__)
        raise Problem(tr(UNREACHABLE)) from e
    # 401 is the key. A 403 is about the person (say, they haven't signed in
    # to Requestarr yet), so it's passed on in Requestarr's words.
    if r.status_code == 401:
        raise Problem(tr(KEY_REFUSED))
    return r


def _json(r: httpx.Response) -> dict:
    try:
        data = r.json()
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _detail(r: httpx.Response) -> str:
    detail = _json(r).get("detail")
    if isinstance(detail, str) and detail.strip():
        return detail.strip()[:500]
    return tr("Requestarr answered {code}.", code=r.status_code)


def ping(conn: connections.Conn | None = None) -> str:
    """Check the address and key. Returns Requestarr's version; raises Problem."""
    r = _call(None, "GET", "/api/service/ping", conn=conn)
    if r.status_code == 404:
        raise Problem(tr("That address answered, but it has no service API. Is Requestarr up to date?"))
    if r.status_code != 200 or not _json(r).get("ok"):
        raise Problem(_detail(r))
    return str(_json(r).get("version") or "")


def lookup(name: str, conn: connections.Conn | None = None) -> tuple[str, str | None] | None:
    """Requestarr's own spelling of a profile name and its user_ref, or None
    when it has no such profile. Raises Problem when it can't be asked."""
    r = _call(None, "GET", "/api/service/ping", conn=conn, as_name=name)
    if r.status_code != 200:
        raise Problem(_detail(r))
    data = _json(r)
    if not data.get("user"):
        return None
    ref = data.get("user_ref")
    return str(data["user"])[:64], (str(ref)[:32] if ref else None)


def still_linked(user: User, conn: connections.Conn | None = None) -> str | None:
    """None when the linked profile is still the same one in Requestarr;
    otherwise why not, for the page. A link made before Requestarr had
    user_ref is pinned the first time it's checked."""
    name = profile_name(user)
    if not name:
        return tr(NOT_LINKED)
    try:
        found = lookup(name, conn)
    except Problem as e:
        return str(e)
    if found is None:
        return tr(
            "Requestarr has no profile named {name} any more. An admin needs to link you again on Users.",
            name=name,
        )
    _, ref = found
    if ref and user.requestarr_ref and ref != user.requestarr_ref:
        return tr(RELINK)
    if ref and not user.requestarr_ref:
        user.requestarr_ref = ref
    return None


def profile_line(user: User, conn: connections.Conn | None = None) -> str:
    """Whether Requestarr knows this person, in a sentence for Settings."""
    name = profile_name(user)
    if not name:
        return tr("You aren't linked to a Requestarr profile yet; link yourself on Users.")
    try:
        found = lookup(name, conn)
    except Problem:
        return ""
    if found is None:
        return tr("It has no profile named {name} any more; link yourself again on Users.", name=name)
    spelled, ref = found
    if ref and user.requestarr_ref and ref != user.requestarr_ref:
        return tr(
            "Its {spelled} was removed and made again since you were linked; link yourself again on Users.",
            spelled=spelled,
        )
    return tr("You are {spelled} there.", spelled=spelled)


def check(url: str, key: str, user: User | None = None) -> str:
    """Try an address and key before they're saved. Returns a line for the
    page; raises Problem."""
    conn = connections.Conn(url.rstrip("/"), key, "page", "page")
    try:
        version = ping(conn)
    except Problem as e:
        # Not the words for "I want this": here it's the address.
        if str(e) == tr(UNREACHABLE):
            raise Problem(tr(UNREACHABLE_AT, name="Requestarr")) from e
        raise
    said = tr("Requestarr {version} answered and took the key.", version=version)
    if user is not None:
        said += " " + profile_line(user, conn)
    return " ".join(said.split())


def _body(db: Session, game: Game, console: Console) -> dict:
    names = [
        n
        for (n,) in db.query(GameVersion.name).filter(GameVersion.game_id == game.id).order_by(GameVersion.id)
    ][:MAX_NAMES]
    body = {
        "kind": "game",
        "platform": console.slug,
        "title": game.title,
        "key": title_key(game.title),
        "names": names,
    }
    site = (settings.public_url or "").strip().rstrip("/")
    if site:
        body["link"] = f"{site}/consoles/{console.slug}/games/{game.slug}"
    return body


def ask(db: Session, user: User, mark: Mark, game: Game, console: Console) -> None:
    """Send the request and note on the mark how it went. Never raises."""
    mark.request_id = mark.request_status = mark.request_note = None
    # The same Requestarr profile as when they were linked? (One quick ping.)
    problem = still_linked(user)
    if problem:
        mark.request_note = problem
        return
    try:
        r = _call(user, "POST", "/api/service/requests", json=_body(db, game, console))
    except Problem as e:
        mark.request_note = str(e)
        return
    data = _json(r)
    if r.status_code in (200, 201):
        mark.request_id = data.get("id") if isinstance(data.get("id"), int) else None
        mark.request_status = str(data.get("status") or "pending")[:16]
        return
    # Already asked for (by anyone), already on the server or wanted in
    # Arcadarr (409), a limit reached (429), no such profile (404), Arcadarr
    # not there (422, 502, 503): Requestarr's own words, plus its request
    # when there is one.
    existing = data.get("request") if isinstance(data.get("request"), dict) else None
    if existing:
        mark.request_status = str(existing.get("status") or "")[:16] or None
        rid = existing.get("id")
        if existing.get("mine") is True and isinstance(rid, int):
            # They had already asked in Requestarr itself: follow that one.
            mark.request_id = rid
            return
        # Someone else's: Requestarr shows only what and where, no id.
    mark.request_note = _detail(r)
    log.info("Requestarr didn't take a request for game %s: %s", game.id, r.status_code)


def cancel(user: User, mark: Mark) -> None:
    """Take back a request still waiting for approval. Never raises."""
    if mark.request_id is None or mark.request_status != "pending":
        return
    cancel_id(user, mark.request_id)


def cancel_id(user: User, request_id: int) -> None:
    """Take back this person's request ``request_id``. Never raises."""
    if not profile_name(user):
        return
    try:
        _call(user, "DELETE", f"/api/service/requests/{request_id}")
    except Problem:
        pass


def refresh(user: User, marks: list[Mark]) -> bool:
    """Bring the request status on these marks up to date. Returns whether
    anything changed; quietly keeps the old status when Requestarr is away."""
    asked = [m for m in marks if m.request_id is not None]
    if not asked or not profile_name(user) or not configured():
        return False
    try:
        r = _call(user, "GET", "/api/service/requests", params={"kind": "game"})
    except Problem:
        return False
    if r.status_code != 200:
        return False
    try:
        rows = r.json()
    except (ValueError, RecursionError):
        return False
    by_id = (
        {row["id"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), int)}
        if isinstance(rows, list)
        else {}
    )
    changed = False
    for m in asked:
        row = by_id.get(m.request_id)
        if row is None:
            continue  # someone else's request, or removed: keep what we knew
        status = str(row.get("status") or "")[:16] or None
        note = row.get("decline_reason") or row.get("error") or None
        note = str(note)[:500] if note else None
        if (status, note) != (m.request_status, m.request_note):
            m.request_status, m.request_note = status, note
            changed = True
    return changed
