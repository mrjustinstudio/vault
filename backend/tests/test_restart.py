"""Restart from the account menu: admins only, signed in, refused while a
reading or a restore runs, and written to Events."""

import time

import pytest

from thevault.api import system as system_api
from thevault.services import runner

from .conftest import client_for, make_user, sign_in


@pytest.fixture
def stops(monkeypatch):
    called = []
    # Restart closes the runner for good; the next test gets it open again.
    monkeypatch.setattr(runner, "_closing", False)
    monkeypatch.setattr(system_api, "RESTART_DELAY", 0)
    monkeypatch.setattr(system_api, "_stop_process", lambda: called.append(True))
    return called


def _wait_for(called, seconds=2.0):
    end = time.monotonic() + seconds
    while not called and time.monotonic() < end:
        time.sleep(0.02)
    return bool(called)


def test_an_admin_restarts_and_it_is_an_event(admin_client, stops):
    boot = admin_client.get("/api/system/status").json()["boot"]
    r = admin_client.post("/api/system/restart")
    assert r.status_code == 202 and r.json() == {"restarting": True, "boot": boot}
    assert _wait_for(stops)
    # No reading starts once the restart is under way.
    assert runner.start("games") is None
    events = admin_client.get("/api/system/events", params={"area": "system"}).json()["events"]
    assert [e["action"] for e in events] == ["system.restart"]


def test_everyone_else_cannot(app, admin_client, stops):
    make_user(admin_client)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.post("/api/system/restart").status_code == 403
    key = admin_client.post("/api/api-keys", json={"name": "Dashboard"}).json()["key"]
    with client_for(app) as c:
        c.headers["X-Api-Key"] = key
        assert c.post("/api/system/restart").status_code == 403
    with client_for(app) as stranger:
        assert stranger.post("/api/system/restart").status_code == 401
    time.sleep(0.1)
    assert stops == []


def test_not_while_a_reading_runs(admin_client, stops, monkeypatch):
    def busy():
        raise runner.Busy()

    monkeypatch.setattr(runner, "close_for_restart", busy)
    r = admin_client.post("/api/system/restart", headers={"Accept-Language": "de"})
    assert r.status_code == 409
    assert r.json()["detail"] == "Gerade werden Daten gelesen. Versuche es erneut, wenn das fertig ist."
    time.sleep(0.1)
    assert stops == []
    assert admin_client.get("/api/system/events", params={"area": "system"}).json()["events"] == []
