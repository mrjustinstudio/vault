"""The holes 0.9.1 closes in 0.9.0. Each test here fails on 0.9.0 itself.

1. A request of any size was read whole, before anyone signed in.
2. A removed profile's sign-in opened the next profile added (SQLite gives it
   the same id, and every session number started at 0).
3. A page of another site, or of a sibling app on the same server name, could
   make changes with the browser's sign-in cookie.
4. Changing only a connection's address sent the saved key to the new one.
"""

from __future__ import annotations

import time

import httpx
import pytest
from sqlalchemy import select

from thevault import connections, models, sessions
from thevault.auth import COOKIE
from thevault.db import SessionLocal
from thevault.sources import http as net

from .conftest import client_for, make_user, setup_form, sign_in
from .test_connections import apps  # noqa: F401  (the fixture)
from .test_library import KEY as ARC_KEY
from .test_library import URL as ARC_URL
from .test_requests import KEY as REQ_KEY
from .test_requests import URL as REQ_URL

# 1. Request size


def _big(n: int) -> bytes:
    return b'{"username": "nobody", "password": "' + b"x" * n + b'"}'


def test_no_request_body_over_a_megabyte_is_read(client):
    """Anyone who reaches the server could send a body of any size, before
    signing in, and the server kept it all in memory."""
    for path in ("/api/auth/login", "/api/auth/setup"):
        r = client.post(path, content=_big(1024 * 1024 + 10), headers={"content-type": "application/json"})
        assert r.status_code == 413, (path, r.status_code)

    # Sent in pieces, with no length given beforehand: the same.
    def pieces():
        for _ in range(40):
            yield b"x" * 65536

    r = client.post("/api/auth/login", content=pieces(), headers={"content-type": "application/json"})
    assert r.status_code == 413

    # Everyday requests are far smaller and go through as before.
    r = client.post("/api/auth/login", json={"username": "nobody", "password": "wrong password 1"})
    assert r.status_code == 401
    assert client.post("/api/auth/setup", json=setup_form()).status_code == 200


# 2. A removed profile's sign-in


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


@pytest.mark.parametrize("changed_password", [False, True])
def test_a_removed_profile_cannot_open_the_next_admin(app, admin_client, changed_password):
    """With an admin-picked password, both the removed profile and the next
    one change it at their first sign-in, so on 0.9.0 their numbers met at
    1 as well as at 0."""
    made = make_user(admin_client, "old friend", must_change_password=changed_password)
    friend = sign_in(app, "old friend", "first password 1")
    if changed_password:
        r = friend.post(
            "/api/auth/password",
            json={"current_password": "first password 1", "new_password": "my own password 2"},
        )
        assert r.status_code == 200, r.text
    kept = _cookie(friend)
    assert _who(_with_cookie(app, kept)) == "old friend"

    assert admin_client.delete(f"/api/users/{made['id']}").status_code == 204
    new = make_user(admin_client, "new admin", role="admin", must_change_password=changed_password)
    assert new["id"] == made["id"], "SQLite gave the new profile the removed one's id"
    admin = sign_in(app, "new admin", "first password 1")
    if changed_password:
        r = admin.post(
            "/api/auth/password",
            json={"current_password": "first password 1", "new_password": "admin's own password 3"},
        )
        assert r.status_code == 200, r.text

    old = _with_cookie(app, kept)
    assert _who(old) is None
    assert old.get("/api/users").status_code == 401
    assert old.get("/api/me/games").status_code == 401
    # The new admin is signed in as normal.
    assert _who(admin) == "new admin"


def test_a_profile_made_before_the_fix_turns_away_older_sign_ins(app, admin_client):
    """Profiles made by 0.9.0 started at 0. A sign-in from before a profile
    was made can't be that profile's, so it is turned away even when its
    numbers fit; nobody is signed out by the update."""
    made = make_user(admin_client, "old friend", must_change_password=False)
    with SessionLocal() as db:
        db.get(models.User, made["id"]).session_epoch = 0  # made by 0.9.0
        db.commit()
        kept = sessions.make_token(db, made["id"], 0, now=time.time() - 60)
    assert admin_client.delete(f"/api/users/{made['id']}").status_code == 204
    new = make_user(admin_client, "new admin", role="admin", must_change_password=False)
    assert new["id"] == made["id"]
    with SessionLocal() as db:
        db.get(models.User, new["id"]).session_epoch = 0
        db.commit()
        fresh = sessions.make_token(db, new["id"], 0)

    assert _who(_with_cookie(app, kept)) is None
    assert _who(_with_cookie(app, fresh)) == "new admin"


def test_a_profile_from_0_9_0_stays_signed_in(app, admin_client):
    """A sign-in made after the profile, by 0.9.0, still counts after the update."""
    made = make_user(admin_client, "kid", must_change_password=False)
    with SessionLocal() as db:
        user = db.get(models.User, made["id"])
        user.session_epoch = 0
        db.commit()
        token = sessions.make_token(db, made["id"], 0, now=time.time() + 2)
    assert _who(_with_cookie(app, token)) == "kid"


# 3. Changes sent by another site


@pytest.mark.parametrize("where", ["cross-site", "same-site"])
def test_a_change_from_another_site_is_refused(app, admin_client, where):
    """A sibling app's page gets the sign-in cookie sent with its requests
    (SameSite=Lax). Without asking first (CORS) it can only send a plain POST,
    so on 0.9.0 it could sign the person out, or make an admin start a data
    refresh. Whatever comes with another site's mark is refused now."""
    r = admin_client.post("/api/auth/logout", headers={"sec-fetch-site": where})
    assert r.status_code == 403
    assert "another site" in r.json()["detail"]
    assert _who(admin_client) == "Boss", "still signed in"
    r = admin_client.post(
        "/api/users",
        json={"username": "intruder", "password": "intruder password 1", "role": "admin"},
        headers={"sec-fetch-site": where},
    )
    assert r.status_code == 403, r.text
    assert "intruder" not in [u["username"] for u in admin_client.get("/api/users").json()]
    # Reading is not a change.
    assert admin_client.get("/api/users", headers={"sec-fetch-site": where}).status_code == 200


def test_the_vaults_own_pages_and_scripts_still_make_changes(app, admin_client):
    r = admin_client.post(
        "/api/users",
        json={"username": "kid", "password": "first password 1"},
        headers={"sec-fetch-site": "same-origin"},
    )
    assert r.status_code == 201, r.text
    # A script sends no Sec-Fetch-Site.
    r = admin_client.post("/api/users", json={"username": "kid two", "password": "first password 1"})
    assert r.status_code == 201, r.text
    # Typing the address in, or a bookmark.
    assert admin_client.get("/api/auth/status", headers={"sec-fetch-site": "none"}).status_code == 200
    assert admin_client.post("/api/auth/logout", headers={"sec-fetch-site": "same-origin"}).status_code == 200


# 4. A saved key and a new address


@pytest.mark.parametrize("service", ["arcadarr", "requestarr"])
def test_a_saved_key_never_follows_a_new_address(admin_client, apps, monkeypatch, service):  # noqa: F811
    """An admin who changes only the address must paste the key again: the
    new address is never called, and never with the saved key."""
    url, key = (ARC_URL, ARC_KEY) if service == "arcadarr" else (REQ_URL, REQ_KEY)
    assert (
        admin_client.put(f"/api/connections/{service}", json={"url": url, "api_key": key}).status_code == 200
    )

    seen = []
    inner = net.TRANSPORT

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.host.endswith(".test"):
            return inner.handle_request(request)
        return httpx.Response(200, json={})

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(record))
    new_places = [
        "http://somewhere-else.example:6502",
        url.replace("http://", "https://"),
        url.rsplit(":", 1)[0] + ":7777",
        url + "/other",
        url.replace("http://", "http://someone@"),
    ]
    for place in new_places:
        for body in ({"url": place}, {"url": place, "api_key": ""}, {"url": place, "api_key": "   "}):
            r = admin_client.put(f"/api/connections/{service}", json=body)
            assert r.status_code == 422, (place, r.text)
            assert "paste" in r.json()["detail"] and "Nothing was saved." in r.json()["detail"]
    assert seen == []
    assert connections.get(service).url == url.rstrip("/")

    # The same address (a slash at the end doesn't make it another) keeps the key.
    r = admin_client.put(f"/api/connections/{service}", json={"url": url.rstrip("/") + "/"})
    assert r.status_code == 200, r.text
    assert seen and all(".test" in u for u in seen)
