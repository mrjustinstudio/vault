"""System > Events: what happened and who did it, admin actions included
(DESIGN-RULES.md, B4). Each event keeps an action code ("user.add") and
the name it was done to; the page says it in the reader's language.

Events are kept 90 days. When someone is removed, or deletes their own
profile, their name comes out of every event: who did it and what it was
done to. The callers add the event to their own session and commit it with
the change itself, so an event is never written for a change that failed.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Event, User, utcnow

log = logging.getLogger(__name__)

KEEP_DAYS = 90

# Every action an event can have; the page has words for each.
ACTIONS = frozenset(
    {
        "setup.admin",
        "account.password",
        "account.sign_out_everywhere",
        "account.delete",
        "account.import",
        "user.add",
        "user.make_admin",
        "user.make_user",
        "user.turn_off",
        "user.turn_on",
        "user.link",
        "user.unlink",
        "user.reset_password",
        "user.remove",
        "settings.save",
        "connection.save",
        "connection.remove",
        "connection.contact",
        "key.add",
        "key.remove",
        "backup.make",
        "backup.download",
        "backup.upload",
        "backup.delete",
        "backup.restore",
        "data.refresh",
        "pictures.on",
        "pictures.off",
        "logs.clear",
        "system.restart",
    }
)


def record(
    db: Session,
    action: str,
    *,
    by: User | None = None,
    target: str | None = None,
    target_user: User | None = None,
) -> None:
    """Add an event to ``db``'s session; it is written with the caller's
    commit."""
    if action not in ACTIONS:
        raise ValueError(f"unknown event action {action!r}")
    name = target_user.username if target_user is not None else target
    db.add(
        Event(
            action=action,
            user_id=by.id if by is not None else None,
            who=by.username if by is not None else None,
            target_user_id=target_user.id if target_user is not None else None,
            target=(name or None) and name[:200],
        )
    )


def note(action: str, *, by: User | None = None, target: str | None = None) -> None:
    """Write an event in a session of its own, for a change already saved
    elsewhere (a backup, a restore). After a restore the person may not be
    in the database any more, or their id may be someone else's: then only
    their name is kept. A failure here
    is logged and never undoes or fails the change itself."""
    if action not in ACTIONS:
        raise ValueError(f"unknown event action {action!r}")
    try:
        with SessionLocal() as db:
            same = db.get(User, by.id) if by is not None else None
            if by is not None and (same is None or same.username != by.username):
                # Not there, or the id is someone else's now: keep only the name.
                db.add(Event(action=action, who=by.username, target=(target or None) and target[:200]))
            else:
                record(db, action, by=by, target=target)
            db.commit()
    except Exception:
        log.exception("Couldn't write the %s event", action)


def forget(db: Session, user_id: int) -> None:
    """Take a removed person's name out of every event."""
    db.execute(update(Event).where(Event.user_id == user_id).values(who=None, user_id=None))
    db.execute(update(Event).where(Event.target_user_id == user_id).values(target=None, target_user_id=None))


def prune(db: Session) -> int:
    """Delete events older than KEEP_DAYS; returns how many went."""
    gone = db.execute(delete(Event).where(Event.at < utcnow() - timedelta(days=KEEP_DAYS))).rowcount
    return gone or 0


def prune_old() -> None:
    """The daily job: drop events older than 90 days."""
    with SessionLocal() as db:
        gone = prune(db)
        db.commit()
    if gone:
        log.info("Events: %d older than %d days deleted", gone, KEEP_DAYS)
