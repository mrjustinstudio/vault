"""Shared bits for the API routes: the public shape of a profile and the
user-name rules."""

from __future__ import annotations

import re

from fastapi import HTTPException

from ..models import User
from ..words import tr

_USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{1,31}$")


def clean_username(raw: str) -> str:
    name = " ".join((raw or "").split())
    if not _USERNAME.match(name):
        raise HTTPException(
            status_code=422,
            detail=tr("User names are 2 to 32 letters, numbers, spaces, dots, dashes or underscores."),
        )
    return name


def username_key(name: str) -> str:
    return " ".join(name.split()).lower()


def user_out(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "display_name": u.display_name,
        "role": u.role,
        "is_admin": u.is_admin,
        "is_active": u.is_active,
        "server_games_mine": u.counts_server_games,
        "pick_together": u.picks_together,
        # None: match each game's console.
        "controller_style": u.controller_style,
        "share_ratings": u.shares_ratings,
        "requestarr_name": u.requestarr_name,
        "must_change_password": u.must_change_password,
        "language": u.language,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }
