"""System > Events: admin actions are written down, a removed person's name
comes out of them, old ones go after 90 days; and each person's language."""

from datetime import timedelta

import pytest

from thevault import models
from thevault.db import SessionLocal
from thevault.services import events

from .conftest import ADMIN, make_user, sign_in


def listed(client, **params):
    r = client.get("/api/system/events", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def actions(client, **params):
    return [(e["who"], e["action"], e["target"]) for e in listed(client, **params)["events"]]


def test_admin_actions_are_written_down_newest_first(admin_client):
    kid = make_user(admin_client, "kid")
    assert admin_client.patch(f"/api/users/{kid['id']}", json={"role": "admin"}).status_code == 200
    # Saving the same again isn't a new event.
    assert admin_client.patch(f"/api/users/{kid['id']}", json={"role": "admin"}).status_code == 200
    assert admin_client.patch(f"/api/users/{kid['id']}", json={"is_active": False}).status_code == 200
    assert (
        admin_client.post(
            f"/api/users/{kid['id']}/password", json={"password": "temporary pass 9"}
        ).status_code
        == 200
    )
    assert admin_client.put("/api/settings", json={"first_region": "eu"}).status_code == 200
    assert admin_client.post("/api/api-keys", json={"name": "Dashboard"}).status_code == 201
    assert actions(admin_client) == [
        ("Boss", "key.add", "Dashboard"),
        ("Boss", "settings.save", "first_region"),
        ("Boss", "user.reset_password", "kid"),
        ("Boss", "user.turn_off", "kid"),
        ("Boss", "user.make_admin", "kid"),
        ("Boss", "user.add", "kid"),
        ("Boss", "setup.admin", None),
    ]
    assert actions(admin_client, area="user")[-1] == ("Boss", "user.add", "kid")
    assert len(actions(admin_client, area="user")) == 4


def test_events_come_a_page_at_a_time(admin_client):
    for n in range(5):
        make_user(admin_client, f"kid{n}")
    first = listed(admin_client, limit=4)
    assert first["more"] is True and len(first["events"]) == 4 and first["kept_days"] == 90
    rest = listed(admin_client, limit=4, before=first["events"][-1]["id"])
    assert rest["more"] is False
    assert [e["action"] for e in rest["events"]] == ["user.add", "setup.admin"]


def test_only_admins_see_events(app, admin_client):
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/system/events").status_code == 403
    assert admin_client.get("/api/system/events", params={"area": "user.%"}).status_code == 422


def test_a_removed_persons_name_comes_out_of_every_event(app, admin_client):
    kid = make_user(admin_client, "kid", must_change_password=False)
    helper = make_user(admin_client, "helper", role="admin", must_change_password=False)
    h = sign_in(app, "helper", "first password 1")
    assert h.patch(f"/api/users/{kid['id']}", json={"is_active": False}).status_code == 200
    assert admin_client.delete(f"/api/users/{kid['id']}").status_code == 204
    assert admin_client.delete(f"/api/users/{helper['id']}").status_code == 204
    got = actions(admin_client)
    assert got[:3] == [
        ("Boss", "user.remove", None),
        ("Boss", "user.remove", None),
        (None, "user.turn_off", None),
    ]
    assert all("kid" not in str(e) and "helper" not in str(e) for e in got)


def test_deleting_my_own_profile_takes_my_name_out(app, admin_client):
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert (
        kid.post(
            "/api/auth/password",
            json={"current_password": "first password 1", "new_password": "my own pass 77"},
        ).status_code
        == 200
    )
    assert kid.post("/api/me/delete", json={"password": "my own pass 77"}).status_code == 204
    got = actions(admin_client)
    assert got[:2] == [(None, "account.delete", None), (None, "account.password", None)]
    assert all("kid" not in str(e) for e in got)


def test_a_failed_change_writes_no_event(admin_client):
    me = admin_client.get("/api/auth/status").json()["user"]
    assert admin_client.delete(f"/api/users/{me['id']}").status_code == 409
    assert admin_client.post("/api/users", json={"username": "x", "password": "short"}).status_code == 422
    assert actions(admin_client) == [("Boss", "setup.admin", None)]


def test_events_older_than_90_days_go(admin_client):
    with SessionLocal() as db:
        old = models.Event(
            action="user.add", who="Boss", target="old", at=models.utcnow() - timedelta(days=91)
        )
        db.add(old)
        db.commit()
    assert ("Boss", "user.add", "old") in actions(admin_client)
    events.prune_old()
    assert ("Boss", "user.add", "old") not in actions(admin_client)
    assert actions(admin_client) == [("Boss", "setup.admin", None)]


def test_an_unknown_action_is_refused():
    with SessionLocal() as db, pytest.raises(ValueError):
        events.record(db, "user.dance")
    with pytest.raises(ValueError):
        events.note("user.dance")


def test_my_language_is_saved_on_my_account(app, admin_client):
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/auth/status").json()["user"]["language"] is None
    r = kid.put("/api/me/language", json={"language": "pt-BR"})
    assert r.status_code == 200 and r.json() == {"language": "pt-BR"}
    assert kid.get("/api/auth/status").json()["user"]["language"] == "pt-BR"
    assert kid.get("/api/me/export").json()["profile"]["language"] == "pt-BR"
    assert kid.put("/api/me/language", json={"language": "xx"}).status_code == 422
    assert kid.put("/api/me/language", json={"language": ""}).json() == {"language": None}
    # Someone else's choice is their own.
    assert admin_client.get("/api/auth/status").json()["user"]["language"] is None
    assert ADMIN["username"] == "Boss"


def test_an_event_after_a_restore_keeps_only_the_name_when_the_id_is_someone_elses(admin_client):
    kid = make_user(admin_client, "kid")
    with SessionLocal() as db:
        someone = db.get(models.User, kid["id"])
        stranger = models.User(id=someone.id, username="helper")
    events.note("backup.restore", by=stranger, target="vault-old.zip")
    with SessionLocal() as db:
        row = db.query(models.Event).filter_by(action="backup.restore").one()
        assert (row.user_id, row.who) == (None, "helper")
