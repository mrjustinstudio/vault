"""Which addresses the web pages answer, so an unknown one gets a real 404.

The browser's router draws every page from index.html, so the server sends
that same file for every page address: with status 200 when the page exists
and 404 when it doesn't. A page about one console, game, series, company or
year is looked up only for a signed-in visitor; anyone else isn't told what
the catalog holds, so for them only the shape of the address counts.
"""

from __future__ import annotations

import re

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import user_from_request
from .models import Company, Console, Game, Series

# Settings and System sections, as the web app's router has them.
SETTINGS_SECTIONS = ("general", "connections", "data", "api")
SYSTEM_SECTIONS = ("status", "tasks", "backup", "updates", "events", "logs")
# Where those pages used to be; the web app sends them on to the new place.
MOVED = ("settings/backups", "settings/status")

PLAIN = {
    "",
    "more",
    "timeline",
    "consoles",
    "search",
    "account",
    "mine",
    "play",
    "own",
    "rate",
    "for-you",
    "lists",
    "import",
    "credits",
    "privacy",
    "users",
    "logs",
    "settings",
    *(f"settings/{s}" for s in SETTINGS_SECTIONS),
    "system",
    *(f"system/{s}" for s in SYSTEM_SECTIONS),
    *MOVED,
}

SEGMENT = r"([^/]+)"


def _console(db: Session, slug: str) -> bool:
    return db.scalar(select(Console.id).where(Console.slug == slug)) is not None


def _game(db: Session, slug: str, game: str) -> bool:
    found = db.scalar(
        select(Game.id)
        .join(Console, Console.id == Game.console_id)
        .where(Console.slug == slug, Game.slug == game)
    )
    return found is not None


def _series(db: Session, slug: str) -> bool:
    return db.scalar(select(Series.id).where(Series.slug == slug)) is not None


def _company(db: Session, slug: str) -> bool:
    return db.scalar(select(Company.id).where(Company.slug == slug)) is not None


def _year(_db: Session, year: str) -> bool:
    from .api.catalog import EARLIEST_YEAR, this_year

    return EARLIEST_YEAR <= int(year) <= this_year() + 1


PATTERNS = (
    (re.compile(rf"consoles/{SEGMENT}"), _console),
    (re.compile(rf"consoles/{SEGMENT}/games/{SEGMENT}"), _game),
    (re.compile(rf"series/{SEGMENT}"), _series),
    (re.compile(rf"companies/{SEGMENT}"), _company),
    (re.compile(r"years/(\d{1,4})"), _year),
)


def page_exists(path: str, request: Request, db: Session) -> bool:
    path = path.strip("/")
    if path in PLAIN:
        return True
    for pattern, found in PATTERNS:
        m = pattern.fullmatch(path)
        if m is None:
            continue
        if user_from_request(request, db) is None:
            return True
        return found(db, *m.groups())
    return False
