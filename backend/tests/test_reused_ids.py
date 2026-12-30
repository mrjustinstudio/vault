"""A removed profile's sign-in never opens the next profile.

SQLite gives a new row the id of the last one removed, so the next profile
added after a removal gets the removed one's id. A sign-in cookie names the
profile by id and its session number (session_epoch), so the number must not
start the same for every new profile."""

from __future__ import annotations

import time

from sqlalchemy import select

from thevault import models, sessions
from thevault.auth import COOKIE
from thevault.db import SessionLocal

from .conftest import client_for, make_user, sign_in


def _cookie(c) -> str:
    value = c.cookies.get(COOKIE)
    assert value, "signed in"
    return value


def _with_cookie(app, value: str):
    c = client_for(app)
    c.cookies.set(COOKIE, value)
    return c


def _who(c) -> str | None:
    user = c.get("/api/auth/status").json()["user"]
    return user and user["username"]


def test_new_profiles_start_at_different_session_numbers(admin_client):
    a = make_user(admin_client, "kid one")
    b = make_user(admin_client, "kid two")
    with SessionLocal() as db:
        epochs = [db.get(models.User, x["id"]).session_epoch for x in (a, b)]
        boss = db.scalar(select(models.User).where(models.User.username_key == "boss"))
        epochs.append(boss.session_epoch)
    assert 0 not in epochs
    assert len(set(epochs)) == 3


def test_a_profile_an_admin_removed_cannot_open_the_next_admin(app, admin_client):
    made = make_user(admin_client, "old friend", must_change_password=False)
    friend = sign_in(app, "old friend", "first password 1")
    kept = _cookie(friend)
    assert _who(_with_cookie(app, kept)) == "old friend"

    assert admin_client.delete(f"/api/users/{made['id']}").status_code == 204
    new = make_user(admin_client, "new admin", role="admin", must_change_password=False)
    assert new["id"] == made["id"], "SQLite gave the new profile the removed one's id"

    old = _with_cookie(app, kept)
    assert _who(old) is None
    assert old.get("/api/users").status_code == 401
    assert old.get("/api/me/games").status_code == 401
    # The new admin signs in as normal.
    assert _who(sign_in(app, "new admin", "first password 1")) == "new admin"


def _token(db, user_id: int, epoch: int, *, now: float | None = None) -> str:
    """A cookie made by hand, with its sign-in kept on the server as
    sessions.start keeps one."""
    sid = f"hand-made-{user_id}-{epoch}-{now}"
    db.add(models.SignIn(user_id=user_id, sid_hash=sessions._digest(sid)))
    db.commit()
    return sessions.make_token(db, user_id, epoch, sid, now=now)


def test_a_profile_that_removed_itself_cannot_open_the_next_admin(app, admin_client):
    made = make_user(admin_client, "old friend", must_change_password=False)
    friend = sign_in(app, "old friend", "first password 1")
    kept = _cookie(friend)

    assert friend.post("/api/me/delete", json={"password": "first password 1"}).status_code == 204
    new = make_user(admin_client, "new admin", role="admin", must_change_password=False)
    assert new["id"] == made["id"]

    old = _with_cookie(app, kept)
    assert _who(old) is None
    assert old.get("/api/users").status_code == 401


def test_a_profile_made_before_the_fix_turns_away_older_sign_ins(app, admin_client):
    """Before new_epoch every profile started at 0. A sign-in from before a
    profile was made can't be that profile's, so it is turned away even
    when its numbers fit."""
    made = make_user(admin_client, "old friend", must_change_password=False)
    with SessionLocal() as db:
        db.get(models.User, made["id"]).session_epoch = 0  # made before the fix
        db.commit()
        kept = _token(db, made["id"], 0, now=time.time() - 60)
    assert admin_client.delete(f"/api/users/{made['id']}").status_code == 204
    # The next profile, the way they were made before the fix: same id, and 0.
    new = make_user(admin_client, "new admin", role="admin", must_change_password=False)
    assert new["id"] == made["id"]
    with SessionLocal() as db:
        db.get(models.User, new["id"]).session_epoch = 0
        db.commit()
        fresh = _token(db, new["id"], 0)

    assert _who(_with_cookie(app, kept)) is None
    assert _who(_with_cookie(app, fresh)) == "new admin"


def test_new_profiles_need_no_clock(app, admin_client):
    """A server clock set back after a profile was made doesn't lock it out:
    only profiles from before the fix are checked against when they were made."""
    made = make_user(admin_client, "sam", must_change_password=False)
    with SessionLocal() as db:
        epoch = db.get(models.User, made["id"]).session_epoch
        token = _token(db, made["id"], epoch, now=time.time() - 3600)
    assert _who(_with_cookie(app, token)) == "sam"
