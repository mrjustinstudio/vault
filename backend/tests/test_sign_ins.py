"""Sign-ins kept on the server: signing out, signing one place out, signing
out everywhere and a new password end them there, so a copied cookie stops
working too."""

import base64

from sqlalchemy import select

from thevault import models, sessions
from thevault.auth import COOKIE, browser_label
from thevault.db import SessionLocal

from .conftest import ADMIN, client_for, make_user, sign_in

FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"
)


def _browser(app, user_agent: str, username="kid", password="first password 1"):
    c = client_for(app)
    c.headers["User-Agent"] = user_agent
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def _copy(app, client):
    other = client_for(app)
    other.cookies.set(COOKIE, client.cookies.get(COOKIE))
    return other


def _me(c) -> int:
    return c.get("/api/me/games").status_code


def test_signing_out_ends_the_sign_in_on_the_server(app, admin_client):
    make_user(admin_client, must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    stolen = _copy(app, kid)
    assert _me(stolen) == 200
    assert kid.post("/api/auth/logout").status_code == 200
    assert _me(kid) == 401
    # A copy of the cookie, taken before, stops working too.
    assert _me(stolen) == 401
    with SessionLocal() as db:
        assert db.scalars(select(models.SignIn).where(models.SignIn.user_id != 1)).all() == []


def test_where_you_are_signed_in_and_signing_one_place_out(app, admin_client):
    made = make_user(admin_client, must_change_password=False)
    pc = _browser(app, FIREFOX)
    phone = _browser(app, IPHONE)
    listed = pc.get("/api/auth/sign-ins").json()["sign_ins"]
    assert [(x["label"], x["kind"]) for x in listed] == [
        ("Safari · iPhone", "web"),
        ("Firefox · Windows", "web"),
    ]
    assert [x["current"] for x in listed] == [False, True]
    assert listed[0]["created_at"].endswith("+00:00")
    # Only the browser and system are kept: no address, no whole User-Agent.
    with SessionLocal() as db:
        row = db.scalars(select(models.SignIn).where(models.SignIn.user_id == made["id"])).first()
        assert set(models.SignIn.__table__.columns.keys()) == {
            "id",
            "user_id",
            "sid_hash",
            "kind",
            "label",
            "created_at",
            "last_seen_at",
        }
        assert "testclient" not in row.label and "Mozilla" not in row.label

    # The lost phone is signed out from the PC.
    phone_id = listed[0]["id"]
    assert pc.delete(f"/api/auth/sign-ins/{phone_id}").status_code == 204
    assert _me(phone) == 401
    assert _me(pc) == 200
    assert pc.delete(f"/api/auth/sign-ins/{phone_id}").status_code == 404
    # Someone else's sign-in can't be ended, or even seen.
    boss_id = admin_client.get("/api/auth/sign-ins").json()["sign_ins"][0]["id"]
    assert pc.delete(f"/api/auth/sign-ins/{boss_id}").status_code == 404
    assert [x["id"] for x in pc.get("/api/auth/sign-ins").json()["sign_ins"]] == [listed[1]["id"]]
    assert _me(admin_client) == 200

    # Signing out this one clears its cookie.
    r = pc.delete(f"/api/auth/sign-ins/{listed[1]['id']}")
    assert r.status_code == 204 and COOKIE in r.headers.get("set-cookie", "")
    assert _me(pc) == 401


def test_signing_out_everywhere_keeps_the_password(app, admin_client):
    make_user(admin_client, must_change_password=False)
    pc = _browser(app, FIREFOX)
    phone = _browser(app, IPHONE)
    stolen = _copy(app, phone)
    assert pc.post("/api/auth/logout-everywhere").status_code == 200
    assert [_me(c) for c in (pc, phone, stolen)] == [401, 401, 401]
    assert _me(admin_client) == 200
    # The same password still signs in.
    again = sign_in(app, "kid", "first password 1")
    assert len(again.get("/api/auth/sign-ins").json()["sign_ins"]) == 1
    events = admin_client.get("/api/system/events?area=account").json()["events"]
    assert events[0]["action"] == "account.sign_out_everywhere"


def test_a_new_password_ends_every_other_sign_in(app, admin_client):
    make_user(admin_client, must_change_password=False)
    pc = _browser(app, FIREFOX)
    phone = _browser(app, IPHONE)
    r = pc.post(
        "/api/auth/password",
        json={"current_password": "first password 1", "new_password": "a brand new password 2"},
    )
    assert r.status_code == 200
    assert _me(phone) == 401
    assert _me(pc) == 200
    assert [x["current"] for x in pc.get("/api/auth/sign-ins").json()["sign_ins"]] == [True]


def test_an_admin_turning_off_or_resetting_ends_every_sign_in(app, admin_client):
    made = make_user(admin_client, must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert (
        admin_client.post(
            f"/api/users/{made['id']}/password", json={"password": "temporary password 9"}
        ).status_code
        == 200
    )
    assert _me(kid) == 401
    kid = sign_in(app, "kid", "temporary password 9")
    assert admin_client.patch(f"/api/users/{made['id']}", json={"is_active": False}).status_code == 200
    with SessionLocal() as db:
        assert db.scalars(select(models.SignIn).where(models.SignIn.user_id == made["id"])).all() == []


def test_api_keys_cant_see_or_end_sign_ins(app, admin_client):
    key = admin_client.post("/api/api-keys", json={"name": "Dashboard"}).json()["key"]
    c = client_for(app)
    c.headers["X-Api-Key"] = key
    assert c.get("/api/auth/sign-ins").status_code == 403
    assert c.post("/api/auth/logout-everywhere").status_code == 403
    assert _me(admin_client) == 200


def test_cookies_from_before_and_the_most_kept(app, admin_client, monkeypatch):
    # A cookie in the old form (no sign-in id), signed right, is turned away.
    with SessionLocal() as db:
        boss = db.scalar(select(models.User).where(models.User.username == ADMIN["username"]))
        payload = f"{boss.id}:{boss.session_epoch}:{int(__import__('time').time())}"
        b64 = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
        old = f"{b64}.{sessions._sign(sessions._secret(db), payload)}"
    c = client_for(app)
    c.cookies.set(COOKIE, old)
    assert _me(c) == 401

    # Past the most kept, the least lately used is dropped.
    monkeypatch.setattr(sessions, "MAX_PER_PROFILE", 2)
    make_user(admin_client, must_change_password=False)
    first = sign_in(app, "kid", "first password 1")
    second = sign_in(app, "kid", "first password 1")
    third = sign_in(app, "kid", "first password 1")
    assert [_me(x) for x in (first, second, third)] == [401, 200, 200]


def test_browser_labels():
    assert browser_label(FIREFOX) == "Firefox · Windows"
    assert browser_label(IPHONE) == "Safari · iPhone"
    edge = "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36 Edg/130.0"
    assert browser_label(edge) == "Edge · Windows"
    android = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
    assert browser_label(android) == "Chrome · Android"
    assert browser_label("") == ""
    assert browser_label("curl/8.0") == ""


def test_last_used_never_holds_up_a_page(app, admin_client):
    """While something else is writing to the database, a page whose
    sign-in is due a "last used" note answers at once and skips the note."""
    import sqlite3
    import time

    from sqlalchemy import update

    from thevault.config import settings
    from thevault.db import note_quietly

    make_user(admin_client, must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    long_ago = models.utcnow() - sessions.SEEN_EVERY * 3
    with SessionLocal() as db:
        db.execute(update(models.SignIn).values(last_seen_at=long_ago))
        db.commit()
    other = sqlite3.connect(settings.db_path, timeout=1)
    try:
        other.execute("BEGIN IMMEDIATE")  # someone else is writing
        started = time.monotonic()
        assert _me(kid) == 200
        assert time.monotonic() - started < 5
    finally:
        other.rollback()
        other.close()
    with SessionLocal() as db:
        seen = db.scalars(select(models.SignIn.last_seen_at)).all()
        assert all(sessions.aware(x) == sessions.aware(long_ago) for x in seen if x is not None)
        # A row deleted meanwhile is simply not updated.
        assert note_quietly(db, update(models.SignIn).where(models.SignIn.id == 10**9).values(label="x"))
    # Once the database is free, the note is written.
    assert _me(kid) == 200
    with SessionLocal() as db:
        assert any(
            sessions.aware(x) > sessions.aware(long_ago)
            for x in db.scalars(select(models.SignIn.last_seen_at))
        )
