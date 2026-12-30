"""Which games are on the server: Arcadarr's library, read every hour.

Arcadarr already checks its files against the same No-Intro and Redump
lists The Vault reads. For each console both know, its "completeness" page
names every list title it has ("owned"), is still looking for ("wanted"),
or lacks. Those list names point straight at The Vault's versions, so each
owned or wanted title lands on the right game here.

Only reads: two kinds of GET with Arcadarr's API key, and nothing is ever
sent back. The key stays in the settings, never in logs or pages.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import timedelta

import httpx
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from .. import __version__, connections
from ..db import SessionLocal
from ..models import SERVER_OWNED, SERVER_WANTED, Console, Game, GameVersion, LoadRun, ServerGame, utcnow
from ..sources import http as net
from ..words import keep, tr, tr_n

log = logging.getLogger(__name__)

SOURCE = "library"
READ_EVERY = timedelta(hours=1)
# Arcadarr allows short bursts; a pause between consoles keeps well under it.
PAUSE_SECONDS = 1.0
NOT_SET = keep(
    "Add Arcadarr's address and API key on Settings > Connections (the key is on Arcadarr's "
    "Settings > Security page), then try again."
)
KEY_REFUSED = keep("Arcadarr turned the API key down. Paste the current one on Settings > Connections.")
_DISC = re.compile(r"\s*\(Disc [^)]*\)", re.I)
_RANK = {SERVER_OWNED: 2, SERVER_WANTED: 1}


class Refused(Exception):
    """Arcadarr said no to the key."""


def configured() -> bool:
    return connections.get("arcadarr").ready


def base_url() -> str:
    return connections.get("arcadarr").url


def version_key(name: str) -> str:
    """A list name as The Vault keeps its versions: discs merged, case ignored."""
    return " ".join(_DISC.sub("", name).split()).lower()


def title_key(title: str) -> str:
    """Arcadarr's way to compare titles: "Legend of Zelda, The" and "The
    Legend of Zelda" are the same."""
    t = title.lower().replace("&", " and ")
    t = re.sub(r",\s*the(?=\s*(?:[-:]|$))", "", t)
    t = re.sub(r"^the\s+", "", t)
    return re.sub(r"[^a-z0-9]+", "", t)


def _client(conn: connections.Conn | None = None) -> httpx.Client:
    # Not the shared one: Arcadarr is on the home network and needs no contact.
    conn = conn or connections.get("arcadarr")
    return httpx.Client(
        base_url=conn.url,
        headers={
            "User-Agent": f"TheVault/{__version__} (reads the library)",
            "X-Api-Key": conn.key,
            "Accept": "application/json",
        },
        timeout=net.TIMEOUT,
        transport=net.TRANSPORT,
    )


def _get(http: httpx.Client, path: str, **params):
    try:
        return net.get_json(http, str(http.base_url.join(path)), params=params or None)
    except net.SourceError as e:
        if "answered 401" in str(e) or "answered 403" in str(e):
            raise Refused(tr(KEY_REFUSED)) from e
        raise


UNREACHABLE_AT = keep("Couldn't reach {name} at that address.")


def check(url: str, key: str) -> str:
    """Try an address and key before they're saved, once: a wrong address
    answers at once instead of being retried. Returns a line for the page;
    raises Refused or net.SourceError."""
    with _client(connections.Conn(url.rstrip("/"), key, "page", "page")) as http:
        try:
            r = http.get("/api/platforms")
        except httpx.HTTPError as e:
            log.info("Arcadarr couldn't be reached for the check: %s", type(e).__name__)
            raise net.SourceError(tr(UNREACHABLE_AT, name="Arcadarr")) from e
    if r.status_code in (401, 403):
        raise Refused(tr(KEY_REFUSED))
    if r.status_code >= 400:
        raise net.SourceError(tr("Arcadarr answered {code}.", code=r.status_code))
    try:
        platforms = r.json()
    except (ValueError, RecursionError):
        platforms = None
    if not isinstance(platforms, list):
        raise net.SourceError(tr("That address answered, but not like Arcadarr does."))
    return tr_n(
        len(platforms),
        "Arcadarr answered and took the key. It has {n} system.",
        "Arcadarr answered and took the key. It has {n} systems.",
    )


def pick(games: list[Game]) -> Game:
    """One list title can name more than one game here ("Tetris" and its
    unlicensed namesake). The best-known one, without a note, is the one."""
    return min(games, key=lambda g: (g.variant is not None, not g.listed, g.id))


def match_console(
    db: Session, console_id: int, items: list[dict]
) -> tuple[dict[int, tuple[str, int | None]], list[str]]:
    """Arcadarr's completeness items -> {game id: (status, Arcadarr id)}, and
    the owned or wanted titles that matched no game."""
    by_name: dict[str, int] = {}
    for game_id, name in db.execute(
        select(GameVersion.game_id, GameVersion.name).join(Game).where(Game.console_id == console_id)
    ):
        by_name.setdefault(version_key(name), game_id)
    games = {g.id: g for g in db.scalars(select(Game).where(Game.console_id == console_id))}
    by_title: dict[str, list[int]] = {}
    for g in games.values():
        by_title.setdefault(title_key(g.title), []).append(g.id)

    found: dict[int, tuple[str, int | None]] = {}
    unmatched: list[str] = []
    for item in items:
        # Only games (objects) with a status this knows; anything odd in
        # Arcadarr's answer is left out instead of stopping the reading.
        status = item.get("status") if isinstance(item, dict) else None
        if not isinstance(status, str) or status not in _RANK:
            continue
        names = item.get("names") if isinstance(item.get("names"), list) else []
        title = item.get("title") if isinstance(item.get("title"), str) else ""
        ids = {by_name[k] for k in (version_key(n) for n in names if isinstance(n, str)) if k in by_name}
        if not ids:
            ids = set(by_title.get(title_key(title), []))
        if not ids:
            unmatched.append(title[:200] or "(no title)")
            continue
        game = pick([games[i] for i in ids])
        old = found.get(game.id)
        if old is None or _RANK[status] > _RANK[old[0]]:
            gid = item.get("game_id")
            found[game.id] = (status, gid if isinstance(gid, int) and not isinstance(gid, bool) else None)
    return found, unmatched


def _unmatched_line(console: str, titles: list[str], shown: int = 10) -> str:
    names = sorted(set(titles), key=str.lower)
    listed = "; ".join(names[:shown])
    more = f"; and {len(names) - shown} more" if len(names) > shown else ""
    n = len(titles)
    return (
        f"{console}: {n} {'title' if n == 1 else 'titles'} in Arcadarr matched no game here: {listed}{more}"
    )


def save_console(db: Session, console_id: int, found: dict[int, tuple[str, int | None]]) -> None:
    db.execute(delete(ServerGame).where(ServerGame.console_id == console_id))
    if found:
        db.execute(
            insert(ServerGame),
            [
                {"game_id": gid, "console_id": console_id, "status": status, "arcadarr_id": aid}
                for gid, (status, aid) in found.items()
            ],
        )


def due() -> bool:
    """True when Arcadarr is set up and the last reading started over an hour ago."""
    if not configured():
        return False
    with SessionLocal() as db:
        last = db.scalar(
            select(LoadRun.started_at).where(LoadRun.source == SOURCE).order_by(LoadRun.id.desc()).limit(1)
        )
    if last is None:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=utcnow().tzinfo)
    return utcnow() - last >= READ_EVERY - timedelta(minutes=5)


def run(
    run_id: int | None = None,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
) -> int:
    """Read Arcadarr's library. Returns the LoadRun id; its ``ok`` says how it went."""
    with session_factory() as db:
        row = db.get(LoadRun, run_id) if run_id else None
        if row is None:
            row = LoadRun(source=SOURCE)
            db.add(row)
            db.commit()
        problems: list[str] = []

        def stage(text: str) -> None:
            log.info("Arcadarr library: %s", text)
            row.stage = text
            db.commit()

        try:
            if not configured():
                raise Refused(NOT_SET)
            with _client() as http:
                stage("Asking Arcadarr for its systems")
                systems = _get(http, "/api/platforms")
                if not isinstance(systems, list):
                    raise net.SourceError("Arcadarr sent something unexpected for its systems")
                theirs = {
                    p["slug"]: p.get("game_count") or 0
                    for p in systems
                    if isinstance(p, dict) and isinstance(p.get("slug"), str)
                }
                with_games = {cid for (cid,) in db.execute(select(Game.console_id).distinct())}
                consoles = [
                    c
                    for c in db.scalars(select(Console).order_by(Console.name))
                    if c.id in with_games and theirs.get(c.slug)
                ]
                # Consoles Arcadarr no longer has (or has emptied) lose their marks.
                gone = [cid for cid in with_games if cid not in {c.id for c in consoles}]
                if gone:
                    db.execute(delete(ServerGame).where(ServerGame.console_id.in_(gone)))
                    db.commit()

                totals = {"owned": 0, "wanted": 0, "unmatched": 0}
                for n, c in enumerate(consoles, 1):
                    if n > 1:
                        net.sleep(PAUSE_SECONDS)
                    stage(f"Reading {c.name}, {n} of {len(consoles)}")
                    try:
                        page = _get(http, f"/api/platforms/{c.slug}/completeness", include="unlicensed")
                    except net.SourceError as e:
                        problems.append(f"Couldn't read {c.name}: {e}")
                        continue
                    items = page.get("items") if isinstance(page, dict) else None
                    if not isinstance(items, list):
                        problems.append(f"Couldn't read {c.name}: Arcadarr sent something unexpected")
                        continue
                    found, unmatched = match_console(db, c.id, items)
                    save_console(db, c.id, found)
                    db.commit()
                    owned = sum(1 for s, _ in found.values() if s == SERVER_OWNED)
                    totals["owned"] += owned
                    totals["wanted"] += len(found) - owned
                    totals["unmatched"] += len(unmatched)
                    if unmatched:
                        problems.append(_unmatched_line(c.name, unmatched))

            row.counts = json.dumps({"consoles": len(consoles), **totals})
            row.ok = True
            row.stage = "Done"
        except (Refused, net.SourceError) as e:
            db.rollback()
            row = db.get(LoadRun, row.id)
            row.ok, row.stage = False, "Stopped"
            row.error = str(e)[:1000]
            log.warning("Arcadarr library stopped: %s", row.error)
        except Exception as e:  # keep the run row honest, then let the log show the details
            db.rollback()
            row = db.get(LoadRun, row.id)
            row.ok, row.stage = False, "Stopped"
            row.error = f"Unexpected error: {type(e).__name__}"
            log.exception("Arcadarr library failed")
        finally:
            row.problems = "\n".join(problems)[:20_000] or None
            row.finished_at = utcnow()
            db.commit()
            if row.ok:
                log.info("Arcadarr library read: %s", row.counts)
        return row.id
