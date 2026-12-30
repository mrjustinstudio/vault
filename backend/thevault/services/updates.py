"""Is there a newer release, and what changed in each? Once a day, when the
setting allows it.

Asks GitHub for the repo's releases: one plain GET with no sign-in and
nothing about this server but the app's name and version in the User-Agent
(GitHub turns away requests without one). Drafts, pre-releases and tags with
a hyphen (v1.0.0-rc1) are skipped. Each release's notes are kept for System >
Updates. Offline or refused, it says nothing and tries again the next day.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta

import httpx

from .. import __version__
from ..models import Setting, utcnow
from ..sources import http as net

log = logging.getLogger(__name__)

RELEASES_URL = "https://api.github.com/repos/mrjustinstudio/vault/releases?per_page=30"
GITHUB = "https://github.com/"
# A release's notes are kept up to this many characters.
NOTES_MAX = 20_000
EVERY = timedelta(hours=24)
STATE_KEY = "updates.state"


def _version(text: str | None) -> tuple[int, ...] | None:
    """(1, 2, 3) for "v1.2.3" or "1.2.3"; None for anything else,
    pre-releases ("1.0.0-rc1") included."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def _running(current: str | None) -> tuple[tuple[int, ...] | None, bool]:
    """(1, 2, 3) and whether it's a pre-release, for the version this server
    runs ("1.2.3-beta.1" is (1, 2, 3) and a pre-release)."""
    text = (current if current is not None else __version__).split("+")[0]
    return _version(text.split("-")[0]), "-" in text


def _newer(tag: str, current: str | None = None) -> bool:
    """Whether this full release is newer than the running version. The full
    release of a beta someone runs (1.2.3 for 1.2.3-beta.1) is newer."""
    theirs, (ours, pre) = _version(tag), _running(current)
    if theirs is None or ours is None:
        return False
    width = max(len(theirs), len(ours))
    theirs, ours = theirs + (0,) * (width - len(theirs)), ours + (0,) * (width - len(ours))
    return theirs > ours or (pre and theirs == ours)


def enabled() -> bool:
    from .. import server_settings
    from ..db import SessionLocal

    with SessionLocal() as db:
        return server_settings.read_all(db)["update_check"] == "on"


def _read_state() -> dict:
    from ..db import SessionLocal

    with SessionLocal() as db:
        row = db.get(Setting, STATE_KEY)
    try:
        return json.loads(row.value) if row is not None and row.value else {}
    except ValueError:
        return {}


def _write_state(state: dict) -> None:
    from ..db import SessionLocal

    with SessionLocal() as db:
        row = db.get(Setting, STATE_KEY)
        if row is None:
            db.add(Setting(key=STATE_KEY, value=json.dumps(state)))
        else:
            row.value = json.dumps(state)
        db.commit()


def check() -> dict:
    """Ask GitHub now. Keeps the answer; a failure keeps the last good one."""
    state = _read_state()
    state["checked_at"] = utcnow().isoformat()
    try:
        with httpx.Client(
            timeout=10,
            headers={"User-Agent": f"TheVault/{__version__}", "Accept": "application/vnd.github+json"},
            transport=net.TRANSPORT,
            follow_redirects=True,
        ) as http:
            r = http.get(RELEASES_URL)
        if r.status_code == 404:  # no releases yet
            state.update(latest=None, releases=[], problem=None)
        else:
            r.raise_for_status()
            releases = _releases(r.json())
            state["releases"] = releases
            state["latest"] = {k: v for k, v in releases[0].items() if k != "notes"} if releases else None
            state["problem"] = None
    except httpx.HTTPError as e:
        log.info("Couldn't check for a new version: %s", e.__class__.__name__)
        state["problem"] = "Couldn't reach GitHub."
    except (ValueError, TypeError, AttributeError, RecursionError) as e:
        log.info("GitHub's list of releases couldn't be read: %s", e.__class__.__name__)
        state["problem"] = "GitHub's answer couldn't be read."
    _write_state(state)
    return state


def _releases(data) -> list[dict]:
    """Full releases only, newest version first, each with its notes."""
    if not isinstance(data, list):
        raise ValueError("not a list of releases")
    found = []
    for item in data:
        if not isinstance(item, dict):
            continue
        tag = str(item.get("tag_name") or "")
        if item.get("prerelease") or item.get("draft") or "-" in tag or _version(tag) is None:
            continue
        url = str(item.get("html_url") or "")
        found.append(
            {
                "version": tag,
                "name": str(item.get("name") or tag),
                "url": url if url.startswith(GITHUB) else None,
                "published_at": item.get("published_at"),
                "notes": str(item.get("body") or "")[:NOTES_MAX],
            }
        )
    found.sort(key=lambda r: _version(r["version"]), reverse=True)
    return found


def check_if_due() -> dict | None:
    if not enabled():
        return None
    checked = _read_state().get("checked_at")
    if checked and utcnow() - datetime.fromisoformat(checked) < EVERY:
        return None
    return check()


def status() -> dict:
    """What the status page and the admins' banner show."""
    on = enabled()
    state = _read_state()
    latest = state.get("latest")
    url = latest.get("url") if latest else None
    available = bool(on and latest and _newer(latest["version"]) and str(url or "").startswith(GITHUB))
    return {
        "enabled": on,
        "current": __version__,
        "latest": latest if on else None,
        "available": available,
        "checked_at": state.get("checked_at") if on else None,
        "problem": state.get("problem") if on else None,
    }


def _same(tag: str, current: str | None = None) -> bool:
    """Whether this full release is the one running (a beta is none of them)."""
    theirs, (ours, pre) = _version(tag), _running(current)
    return theirs is not None and theirs == ours and not pre


def history() -> dict:
    """System > Updates: the status, plus every full release with its notes
    and which one this server runs."""
    found = status()
    releases = (_read_state().get("releases") or []) if found["enabled"] else []
    found["releases"] = [
        {**r, "running": _same(r["version"]), "newer": _newer(r["version"])} for r in releases
    ]
    return found
