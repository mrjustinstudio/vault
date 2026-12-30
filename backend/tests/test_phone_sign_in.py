"""The phone app's sign-in: a token sent as Authorization: Bearer in place of
the cookie, a fresh one each time the app opens, and the same rules as the
website (signing out, a new password, an admin turning the person off)."""

from datetime import timedelta

from sqlalchemy import select, update

from thevault import models
from thevault.auth import COOKIE
from thevault.db import SessionLocal

from .conftest import client_for, make_user

PHONE_UA = "okhttp/4.12.0"


def _phone_sign_in(app, username="kid", password="first password 1", device="The Vault app · Android"):
    c = client_for(app)
    c.headers["User-Agent"] = PHONE_UA
    r = c.post(
        "/api/auth/login", json={"username": username, "password": password, "token": True, "device": device}
    )
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    assert COOKIE not in c.cookies  # a phone gets a token, not a cookie
    return c, token


def _as(app, token):
    c = client_for(app)
    c.headers["Authorization"] = f"Bearer {token}"
    return c


def test_a_phone_signs_in_with_a_token_and_shows_on_my_account(app, admin_client):
    make_user(admin_client, must_change_password=False)
    _, token = _phone_sign_in(app)
    phone = _as(app, token)
    assert phone.get("/api/me/marks").status_code == 200
    rows = phone.get("/api/auth/sign-ins").json()["sign_ins"]
    assert [(r["kind"], r["label"], r["current"]) for r in rows] == [
        ("phone", "The Vault app · Android", True)
    ]
    # Without a token, or with a wrong one, nothing works; a wrong token
    # doesn't fall back to a cookie.
    assert client_for(app).get("/api/me/marks").status_code == 401
    assert _as(app, token[:-2] + "00").get("/api/me/marks").status_code == 401
    both = _as(app, "not-a-token")
    both.cookies.set(COOKIE, admin_client.cookies.get(COOKIE))
    assert both.get("/api/me/marks").status_code == 401


def test_the_status_gives_a_fresh_token_and_a_phone_used_monthly_stays_signed_in(app, admin_client):
    make_user(admin_client, must_change_password=False)
    _, token = _phone_sign_in(app)
    fresh = _as(app, token).get("/api/auth/status").json()
    assert fresh["user"]["username"] == "kid" and fresh["token"]
    assert _as(app, fresh["token"]).get("/api/me/marks").status_code == 200
    # A browser's status never carries a token.
    assert "token" not in admin_client.get("/api/auth/status").json()
    # Signed in 40 days ago, used yesterday: still signed in after the next
    # sign-in tidies old ones away.
    with SessionLocal() as db:
        db.execute(
            update(models.SignIn).values(
                created_at=models.utcnow() - timedelta(days=40),
                last_seen_at=models.utcnow() - timedelta(days=1),
            )
        )
        db.commit()
    _phone_sign_in(app)
    assert _as(app, fresh["token"]).get("/api/me/marks").status_code == 200
    # Not opened for 31 days: that sign-in goes.
    with SessionLocal() as db:
        kid = db.scalar(select(models.User).where(models.User.username == "kid"))
        db.execute(
            update(models.SignIn)
            .where(models.SignIn.user_id == kid.id)
            .values(last_seen_at=models.utcnow() - timedelta(days=31))
        )
        db.commit()
    _phone_sign_in(app)
    assert _as(app, fresh["token"]).get("/api/me/marks").status_code == 401


def test_a_browser_cookie_sent_as_a_token_is_not_renewed(app, admin_client):
    # A browser's sign-in runs out 30 days after it signed in: sending its
    # cookie as a token works, but never gives a fresh one.
    cookie = admin_client.cookies.get(COOKIE)
    r = _as(app, cookie).get("/api/auth/status")
    assert r.status_code == 200
    assert r.json()["user"] is not None
    assert "token" not in r.json()


def test_signing_the_phone_out_ends_its_token(app, admin_client):
    make_user(admin_client, must_change_password=False)
    _, token = _phone_sign_in(app)
    phone = _as(app, token)
    assert phone.post("/api/auth/logout").status_code == 200
    assert _as(app, token).get("/api/me/marks").status_code == 401


def test_a_new_password_from_the_phone_gives_it_a_new_token(app, admin_client):
    make_user(admin_client, must_change_password=True)
    _, token = _phone_sign_in(app)
    phone = _as(app, token)
    # Must choose a password first, as on the website.
    assert phone.get("/api/me/marks").status_code == 403
    r = phone.post(
        "/api/auth/password",
        json={"current_password": "first password 1", "new_password": "a brand new one 2"},
    )
    assert r.status_code == 200, r.text
    new = r.json()["token"]
    assert _as(app, token).get("/api/me/marks").status_code == 401
    assert _as(app, new).get("/api/me/marks").status_code == 200
    rows = _as(app, new).get("/api/auth/sign-ins").json()["sign_ins"]
    assert [(r["kind"], r["label"]) for r in rows] == [("phone", "The Vault app · Android")]


def test_turning_the_person_off_or_a_password_reset_signs_phones_out(app, admin_client):
    kid = make_user(admin_client, must_change_password=False)
    _, token = _phone_sign_in(app)
    r = admin_client.post(f"/api/users/{kid['id']}/password", json={"password": "an admin reset 3"})
    assert r.status_code in (200, 204), r.text
    assert _as(app, token).get("/api/me/marks").status_code == 401
    _, token = _phone_sign_in(app, password="an admin reset 3")
    assert _as(app, token).get("/api/me/marks").status_code in (200, 403)
    r = admin_client.patch(f"/api/users/{kid['id']}", json={"is_active": False})
    assert r.status_code == 200, r.text
    assert _as(app, token).get("/api/me/marks").status_code == 401


def test_the_device_name_is_kept_plain(app, admin_client):
    make_user(admin_client, must_change_password=False)
    _, token = _phone_sign_in(app, device='<b>My "phone"</b> https://x.test/' + "x" * 30)
    label = _as(app, token).get("/api/auth/sign-ins").json()["sign_ins"][0]["label"]
    assert "<" not in label and '"' not in label and "/" not in label and len(label) <= 40
    # No name given: the User-Agent's system, or nothing.
    _, token = _phone_sign_in(app, device="")
    assert _as(app, token).get("/api/auth/sign-ins").json()["sign_ins"][0]["label"] == ""
