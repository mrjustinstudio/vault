"""Changing one person's mark on one game, the same way from every place: the
game page's buttons, "Do we already own this?", a list brought in, and the
phone app's sync (api/sync.py).

Each mark keeps two times. ``changed_at`` is when the person made the change:
on a phone without a connection that can be well before it reaches the
server, and a sync keeps whichever change was made last. ``saved_at`` is when
the server wrote it, which is what "what changed since my last visit" asks.
Taking a mark off leaves a MarkRemoval row with the same two times, so a
phone hears about that too; a new mark on the game takes the row away.

Wanting a game asks Requestarr for it, and un-wanting takes back a request
still waiting (services/requesting.py), wherever the change came from.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import FORMS, MARK_OWN, MARK_WANT, Console, Game, Mark, MarkRemoval, User, utcnow
from . import requesting

# The form argument when the change doesn't say: an "own" that stays "own"
# keeps what it said.
KEEP = object()


def utc(value: datetime | None) -> datetime | None:
    """SQLite gives times back without their zone: they are UTC. A time sent
    without a zone is taken as UTC too."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    try:
        return value.astimezone(UTC)
    except OverflowError:
        # The calendar's first or last day in a far time zone, such as
        # 0001-01-01T00:00+14:00: in UTC it falls off the calendar, so it
        # is taken as the calendar's first or last moment.
        return (datetime.min if value.year == 1 else datetime.max).replace(tzinfo=UTC)


def last_change(mark: Mark | None, removal: MarkRemoval | None) -> datetime | None:
    """When the person last changed their mark on the game, if ever."""
    if mark is not None:
        return utc(mark.changed_at or mark.created_at)
    if removal is not None:
        return utc(removal.removed_at)
    return None


def apply(
    db: Session,
    user: User,
    game: Game,
    console: Console,
    mark: str | None,
    form=KEEP,
    at: datetime | None = None,
) -> Mark | None:
    """Set this person's mark on the game to ``mark`` ("own", "want" or None
    to take it off), with ``form`` for an own. ``at`` is when the person made
    the change (now when left out). Doesn't commit. Returns the mark."""
    now = utcnow()
    at = min(utc(at), now) if at is not None else now
    row = db.scalar(select(Mark).where(Mark.user_id == user.id, Mark.game_id == game.id))
    before = (row.status, row.form) if row is not None else None
    if row is not None and row.status == MARK_WANT and mark != MARK_WANT:
        requesting.cancel(user, row)
        row.request_id = row.request_status = row.request_note = None
    if mark is None:
        if row is not None:
            db.delete(row)
            removal = db.get(MarkRemoval, (user.id, game.id))
            if removal is None:
                db.add(MarkRemoval(user_id=user.id, game_id=game.id, removed_at=at, saved_at=now))
            else:
                removal.removed_at, removal.saved_at = at, now
        return None
    if row is None:
        row = Mark(user_id=user.id, game_id=game.id, status=mark, created_at=at)
        db.add(row)
        db.execute(delete(MarkRemoval).where(MarkRemoval.user_id == user.id, MarkRemoval.game_id == game.id))
    elif row.status != mark:
        row.form = None
        row.status = mark
    if row.status != MARK_OWN:
        row.form = None
    elif form is not KEEP:
        row.form = form if form in FORMS else None
    # Ask Requestarr once; a press after a failed try asks again.
    if row.status == MARK_WANT and row.request_id is None and requesting.configured():
        requesting.ask(db, user, row, game, console)
    if before != (row.status, row.form):
        row.changed_at = at
        # After asking Requestarr, which can take a while: a phone asking
        # what changed meanwhile allows for a minute (api/sync.py).
        row.saved_at = utcnow()
    return row


def touched(row: Mark) -> None:
    """A list brought in changed this mark: now is its change."""
    row.changed_at = row.saved_at = utcnow()


def forget_removals(db: Session, user: User) -> None:
    """Removal rows for games that have a mark again (after a list was
    brought in). Doesn't commit."""
    db.execute(
        delete(MarkRemoval).where(
            MarkRemoval.user_id == user.id,
            MarkRemoval.game_id.in_(select(Mark.game_id).where(Mark.user_id == user.id)),
        )
    )
