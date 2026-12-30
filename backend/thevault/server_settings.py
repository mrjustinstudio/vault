"""Server settings admins can change, kept in the settings table.

Only the keys in ``DEFAULTS`` can be read or written through the API; the
table also holds values the app makes itself (the session secret), which
never leave the server.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Setting

# Which region's game names and release dates show first.
REGIONS = ("na", "eu", "jp")
# Daily backups (on/off) and how many to keep (1-30); the daily check for a
# new release (on/off).
DEFAULTS: dict[str, str] = {
    "first_region": "na",
    "backup_daily": "on",
    "backup_keep": "7",
    "update_check": "on",
}


def read_all(db: Session) -> dict[str, str]:
    out = dict(DEFAULTS)
    for key in DEFAULTS:
        row = db.get(Setting, key)
        if row is not None and row.value:
            out[key] = row.value
    return out


def write(db: Session, values: dict[str, str]) -> dict[str, str]:
    for key, value in values.items():
        if key not in DEFAULTS:
            raise KeyError(key)
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=value))
        else:
            row.value = value
    db.commit()
    return read_all(db)
