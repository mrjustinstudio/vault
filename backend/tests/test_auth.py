import logging
import re

import pytest
from fastapi.testclient import TestClient

from thevault import sessions, setup_code
from thevault.auth import COOKIE, wide_proxy_ranges
from thevault.config import settings
from thevault.db import SessionLocal
from thevault.main import asgi_app, create_app

from .conftest import ADMIN, client_for, make_user, setup_form, sign_in


def test_status_before_setup(client):
    r = client.get("/api/auth/status").json()
    assert r == {"setup_needed": True, "user": None}


def test_setup_makes_the_first_admin_and_signs_in(client):
    r = client.post("/api/auth/setup", json=setup_form())
    assert r.status_code == 200
    me = client.get("/api/auth/status").json()
    assert me["setup_needed"] is False
    assert me["user"]["username"] == "Boss"
    assert me["user"]["is_admin"] is True
    assert me["user"]["must_change_password"] is False
    assert client.get("/api/system/status").status_code == 200


def test_setup_only_once(admin_client):
    r = admin_client.post("/api/auth/setup", json={"username": "other", "password": "another password"})
    assert r.status_code == 409


def test_setup_refused_from_outside_the_home_network(app):
    with client_for(app, "8.8.8.8") as c:
        r = c.post("/api/auth/setup", json=setup_form())
        assert r.status_code == 403
        assert c.get("/api/auth/status").json()["setup_needed"] is True


def test_setup_from_outside_allowed_when_switched_on(app, monkeypatch):
    monkeypatch.setattr(settings, "allow_remote_setup", True)
    with client_for(app, "8.8.8.8") as c:
        # The switch skips the home-network check, never the setup code.
        assert c.post("/api/auth/setup", json=ADMIN).status_code == 403
        assert c.post("/api/auth/setup", json=setup_form()).status_code == 200


# ---------- The one-time setup code ----------


def test_setup_code_is_written_to_the_log_and_the_data_folder(app, caplog):
    caplog.set_level(logging.WARNING, logger="thevault")
    with client_for(app):
        code = setup_code.current()
    assert code and re.fullmatch(r"[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}", code)
    assert code in caplog.text and "setup-code.txt" in caplog.text
    assert setup_code.path().read_text(encoding="utf-8").strip() == code


def test_a_restart_keeps_the_same_setup_code(app):
    with client_for(app):
        first = setup_code.current()
    with client_for(create_app()):
        assert setup_code.current() == first


def test_setup_needs_the_right_code(client):
    for body in (ADMIN, {**ADMIN, "setup_code": ""}, {**ADMIN, "setup_code": "AAAA-BBBB-CCCC"}):
        r = client.post("/api/auth/setup", json=body)
        assert r.status_code == 403
        assert "setup-code.txt" in r.json()["detail"]
    assert client.get("/api/auth/status").json()["setup_needed"] is True


def test_setup_code_typed_loosely_still_works(client):
    typed = setup_code.ensure().replace("-", " ").lower()
    assert client.post("/api/auth/setup", json={**ADMIN, "setup_code": typed}).status_code == 200


def test_setup_code_works_once_and_is_deleted(client):
    code = setup_code.ensure()
    assert client.post("/api/auth/setup", json={**ADMIN, "setup_code": code}).status_code == 200
    assert not setup_code.path().exists() and setup_code.current() is None
    again = {"username": "other", "password": "another password", "setup_code": code}
    assert client.post("/api/auth/setup", json=again).status_code == 409


def test_no_setup_code_once_there_is_an_admin(admin_client):
    with client_for(create_app()):  # a restart
        pass
    assert setup_code.current() is None


def test_wrong_setup_codes_count_like_wrong_passwords(app):
    guesser = client_for(app, "192.168.1.20")
    for _ in range(5):
        r = guesser.post("/api/auth/setup", json={**ADMIN, "setup_code": "WRONG"})
        assert r.status_code == 403
    assert guesser.post("/api/auth/setup", json=setup_form()).status_code == 429
    # Another address with the right code isn't locked out.
    assert client_for(app).post("/api/auth/setup", json=setup_form()).status_code == 200


def test_setup_code_comes_back_if_its_file_is_deleted(client, caplog):
    setup_code.clear()
    caplog.set_level(logging.WARNING, logger="thevault")
    assert client.post("/api/auth/setup", json={**ADMIN, "setup_code": "AAAA-BBBB-CCCC"}).status_code == 403
    code = setup_code.current()
    assert code and code in caplog.text
    assert client.post("/api/auth/setup", json=setup_form()).status_code == 200


# ---------- Forwarded addresses: only from trusted proxies ----------


def _served(trusted: str, ip: str) -> TestClient:
    """The app wrapped the way the server runs it, reached from ``ip``."""
    return TestClient(asgi_app(trusted), client=(ip, 50000))


def test_a_visitor_cannot_claim_a_home_address():
    with _served("127.0.0.1", "8.8.4.4") as c:
        r = c.post("/api/auth/setup", json=setup_form(), headers={"X-Forwarded-For": "192.168.1.10"})
        assert r.status_code == 403
        assert "home network" in r.json()["detail"]


def test_a_trusted_proxy_passes_on_the_visitor_address():
    with _served("172.18.0.1", "172.18.0.1") as c:
        outside = c.post("/api/auth/setup", json=setup_form(), headers={"X-Forwarded-For": "8.8.4.4"})
        assert outside.status_code == 403 and "home network" in outside.json()["detail"]
        home = c.post(
            "/api/auth/setup",
            json=setup_form(),
            headers={"X-Forwarded-For": "192.168.1.10", "X-Forwarded-Proto": "https"},
        )
        assert home.status_code == 200
        assert "secure" in home.headers["set-cookie"].lower()


def test_wide_proxy_ranges_are_named():
    assert wide_proxy_ranges("127.0.0.1") == []
    assert wide_proxy_ranges("172.18.0.1, 192.168.1.0/24, ::1") == []
    assert wide_proxy_ranges("127.0.0.1,172.16.0.0/12") == [("172.16.0.0/12", "1,048,576")]
    assert wide_proxy_ranges("*") == [("*", "every")]
    assert wide_proxy_ranges("proxy.example") == []


def test_a_wide_proxy_range_is_warned_about_at_start(monkeypatch, caplog):
    monkeypatch.setattr(settings, "trusted_proxies", "172.16.0.0/12")
    caplog.set_level(logging.WARNING, logger="thevault")
    with client_for(create_app()):
        pass
    assert "THEVAULT_TRUSTED_PROXIES trusts 172.16.0.0/12" in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        {"username": "Boss", "password": "short"},
        {"username": "Boss", "password": "BOSS"},
        {"username": "longenough", "password": "LongEnough"},
        {"username": "x", "password": "a fine password"},
        {"username": "bad/name", "password": "a fine password"},
        {"username": "Boss", "password": "        "},
    ],
)
def test_setup_checks_names_and_passwords(client, body):
    r = client.post("/api/auth/setup", json={**body, "setup_code": setup_code.ensure()})
    assert r.status_code == 422


def test_login_and_logout(app, admin_client):
    c = client_for(app)
    bad = c.post("/api/auth/login", json={"username": "Boss", "password": "nope nope nope"})
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Wrong user name or password."
    unknown = c.post("/api/auth/login", json={"username": "ghost", "password": "nope nope nope"})
    assert unknown.status_code == 401
    assert unknown.json()["detail"] == bad.json()["detail"]
    ok = c.post("/api/auth/login", json={"username": "bOSS", "password": ADMIN["password"]})
    assert ok.status_code == 200
    assert c.get("/api/auth/status").json()["user"]["username"] == "Boss"
    c.post("/api/auth/logout")
    assert c.get("/api/auth/status").json()["user"] is None
    assert c.get("/api/system/status").status_code == 401


def test_cookie_is_httponly_and_lax(app, admin_client):
    c = client_for(app)
    r = c.post("/api/auth/login", json={"username": "Boss", "password": ADMIN["password"]})
    header = r.headers["set-cookie"].lower()
    assert COOKIE in header and "httponly" in header and "samesite=lax" in header
    assert "secure" not in header  # plain http here; https gets Secure


def test_wrong_password_limit(app, admin_client):
    c = client_for(app, "10.0.0.9")
    for _ in range(5):
        assert (
            c.post("/api/auth/login", json={"username": "Boss", "password": "guess guess"}).status_code == 401
        )
    r = c.post("/api/auth/login", json=ADMIN)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    # Another address is not locked out.
    assert client_for(app, "10.0.0.10").post("/api/auth/login", json=ADMIN).status_code == 200


def test_change_own_password_signs_out_other_sessions(app, admin_client):
    other = sign_in(app, "Boss", ADMIN["password"])
    r = admin_client.post(
        "/api/auth/password",
        json={"current_password": ADMIN["password"], "new_password": "a brand new secret"},
    )
    assert r.status_code == 200, r.text
    assert admin_client.get("/api/system/status").status_code == 200  # this session got a new cookie
    assert other.get("/api/system/status").status_code == 401
    assert client_for(app).post("/api/auth/login", json=ADMIN).status_code == 401
    sign_in(app, "Boss", "a brand new secret")


def test_change_password_needs_the_current_one(admin_client):
    r = admin_client.post(
        "/api/auth/password", json={"current_password": "not it at all", "new_password": "a brand new secret"}
    )
    assert r.status_code == 400
    same = admin_client.post(
        "/api/auth/password", json={"current_password": ADMIN["password"], "new_password": ADMIN["password"]}
    )
    assert same.status_code == 422


def test_new_profile_must_choose_its_own_password(app, admin_client):
    make_user(admin_client, "kid", "first password 1")
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/auth/status").json()["user"]["must_change_password"] is True
    assert kid.get("/api/system/status").status_code == 403
    r = kid.post(
        "/api/auth/password", json={"current_password": "first password 1", "new_password": "my own secret"}
    )
    assert r.status_code == 200
    assert kid.get("/api/system/status").status_code == 200
    assert kid.get("/api/auth/status").json()["user"]["must_change_password"] is False


def test_turned_off_profile_cannot_sign_in_and_is_signed_out(app, admin_client):
    kid_id = make_user(admin_client, "kid", "first password 1", must_change_password=False)["id"]
    kid = sign_in(app, "kid", "first password 1")
    assert admin_client.patch(f"/api/users/{kid_id}", json={"is_active": False}).status_code == 200
    assert kid.get("/api/system/status").status_code == 401
    r = client_for(app).post("/api/auth/login", json={"username": "kid", "password": "first password 1"})
    assert r.status_code == 401


def test_tampered_or_old_cookie_is_refused(app, admin_client):
    token = admin_client.cookies.get(COOKIE)
    c = client_for(app)
    c.cookies.set(COOKIE, token[:-1] + ("0" if token[-1] != "0" else "1"))
    assert c.get("/api/system/status").status_code == 401
    with SessionLocal() as db:
        data = sessions.read_token(db, token)
        assert data is not None
        assert sessions.read_token(db, token, now=data.issued + sessions.MAX_AGE + 1) is None
        assert sessions.read_token(db, "garbage") is None
        assert sessions.read_token(db, None) is None
