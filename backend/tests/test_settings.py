from thevault import sessions
from thevault.db import SessionLocal
from thevault.models import Setting

from .conftest import client_for, make_user, sign_in


def test_defaults(admin_client):
    assert admin_client.get("/api/settings").json() == {"first_region": "na"}


def test_admin_changes_the_first_region(app, admin_client):
    r = admin_client.put("/api/settings", json={"first_region": "jp"})
    assert r.status_code == 200 and r.json() == {"first_region": "jp"}
    make_user(admin_client, "kid", "first password 1", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/settings").json() == {"first_region": "jp"}
    # Leaving a field out keeps it.
    assert admin_client.put("/api/settings", json={}).json() == {"first_region": "jp"}


def test_only_admins_change_settings(app, admin_client):
    assert client_for(app).get("/api/settings").status_code == 401
    make_user(admin_client, "kid", "first password 1", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.put("/api/settings", json={"first_region": "eu"}).status_code == 403
    assert admin_client.get("/api/settings").json() == {"first_region": "na"}


def test_unknown_values_are_refused(admin_client):
    assert admin_client.put("/api/settings", json={"first_region": "mars"}).status_code == 422


def test_the_session_secret_never_leaves(admin_client):
    with SessionLocal() as db:
        secret = db.get(Setting, sessions.SECRET_KEY).value
    assert secret
    assert secret not in admin_client.get("/api/settings").text
    r = admin_client.put("/api/settings", json={"session_secret": "x"})
    assert r.status_code == 200 and "session_secret" not in r.json()
    with SessionLocal() as db:
        assert db.get(Setting, sessions.SECRET_KEY).value == secret
