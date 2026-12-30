"""Ready-made lists (services/lists.py has the rules).

GET /api/lists          the consoles that have games, and the choices
GET /api/lists/{kind}   one list (best, launch, japan, four), a page at a time

Anyone signed in. Only this person's own marks are read.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import Console, User
from ..services import lists
from ..words import tr
from .bounds import Offset
from .play import _games

router = APIRouter(tags=["lists"])

MAX_PAGE = 100


def _console(c: Console) -> dict:
    return {
        "slug": c.slug,
        "name": c.name,
        "short_name": c.short_name,
        "launch": {r: getattr(c, f"released_{r}") for r in lists.REGIONS},
    }


@router.get("/lists")
def choices(_: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    return {
        "kinds": list(lists.KINDS),
        "min_ratings": list(lists.MIN_RATINGS),
        "consoles": [_console(c) for c in lists.consoles(db)],
    }


@router.get("/lists/{kind}")
def one_list(
    kind: Literal["best", "launch", "japan", "four"],
    console: str | None = Query(None, max_length=32),
    region: Literal["na", "eu", "jp"] | None = None,
    min_ratings: int = Query(10, ge=0, le=100_000),
    have: Literal["all", "ours"] = "all",
    offset: Offset = 0,
    limit: int = Query(50, ge=1, le=MAX_PAGE),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    """Best first (launch games: by console, then title). For launch games,
    each game says the regions and days it was out on the console's first
    day. On All consoles (no `console`), a game on several consoles shows
    once, and `consoles` lists them all, first one first."""
    c = None
    if console:
        c = db.query(Console).filter_by(slug=console).one_or_none()
        if c is None:
            raise HTTPException(404, tr("No such console."))
    ask = lists.Ask(kind=kind, console=console, region=region, min_ratings=min_ratings, have=have)
    found, total = lists.rows(db, user, ask, offset, limit)
    games = _games(db, user, found, [])
    others = {}
    if lists.grouped(ask):
        others = lists.consoles_of(db, user, ask, [f.igdb_id for _, _, f, _ in found if f and f.igdb_id])
    for card, (g, gc, f, _) in zip(games, found, strict=True):
        if kind == "launch":
            card["launch"] = lists.launched_in(f, gc)
        if lists.grouped(ask):
            here = {"slug": gc.slug, "name": gc.name, "short_name": gc.short_name, "game": g.slug}
            card["consoles"] = others.get(f.igdb_id, [here]) if f and f.igdb_id else [here]
    return {
        "kind": kind,
        "console": _console(c) if c else None,
        "total": total,
        "offset": offset,
        "limit": limit,
        "games": games,
    }
