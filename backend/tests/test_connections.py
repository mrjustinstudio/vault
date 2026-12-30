import json
import logging

import httpx
import pytest

from thevault import connections
from thevault.config import settings
from thevault.services import library, requesting
from thevault.sources import http as net

from .conftest import client_for, make_user, sign_in
from .test_library import KEY as ARC_KEY
from .test_library import URL as ARC_URL
from .test_library import FakeArcadarr
from .test_requests import KEY as REQ_KEY
from .test_requests import URL as REQ_URL
from .test_requests import FakeRequestarr


@pytest.fixture
def apps(monkeypatch):
    """Arcadarr and Requestarr on the home network, neither set up yet."""
    arc, req = FakeArcadarr(), FakeRequestarr()

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.host == "arcadarr.test":
            return arc.handle(request)
        if request.url.host == "requestarr.test":
            return req.handle(request)
        raise AssertionError(f"unexpected host {request.url.host}")

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handle))
    for name in ("arcadarr_url", "arcadarr_api_key", "requestarr_url", "requestarr_api_key"):
        monkeypatch.setattr(settings, name, None)
    return arc, req


NOT_SET = {"url": None, "url_from": None, "key_set": False, "key_from": None, "ready": False}


def test_only_admins(app, admin_client, apps):
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/connections").status_code == 403
    assert kid.put("/api/connections/arcadarr", json={"url": ARC_URL, "api_key": ARC_KEY}).status_code == 403
    with client_for(app) as nobody:
        assert nobody.get("/api/connections").status_code == 401
    assert admin_client.get("/api/connections").json()["arcadarr"] == NOT_SET


def test_paste_the_arcadarr_key(admin_client, apps, caplog):
    arc, _ = apps
    caplog.set_level(logging.DEBUG)
    r = admin_client.put("/api/connections/arcadarr", json={"url": ARC_URL + "/", "api_key": "wrong-key-123"})
    assert r.status_code == 400
    assert r.json()["detail"] == f"{library.KEY_REFUSED} Nothing was saved."
    assert library.configured() is False

    r = admin_client.put("/api/connections/arcadarr", json={"url": ARC_URL, "api_key": f"  {ARC_KEY} "})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["detail"] == "Arcadarr answered and took the key. It has 4 systems. Saved."
    assert body["arcadarr"] == {
        "url": ARC_URL,
        "url_from": "page",
        "key_set": True,
        "key_from": "page",
        "ready": True,
    }
    assert body["requestarr"] == NOT_SET
    # The key never goes back to a browser, or into the logs.
    assert ARC_KEY not in json.dumps(body)
    assert ARC_KEY not in admin_client.get("/api/connections").text
    assert ARC_KEY not in caplog.text
    # The library reading now uses it.
    assert library.configured() is True
    assert admin_client.post("/api/data/library/refresh").status_code == 202
    assert arc.calls["/api/platforms"] >= 2
    assert arc.keys == {"wrong-key-123", ARC_KEY}

    # A new address is checked too, with the key typed again.
    arc.down = True
    r = admin_client.put(
        "/api/connections/arcadarr", json={"url": "http://arcadarr.test:6503", "api_key": ARC_KEY}
    )
    assert r.status_code == 400
    # Tried once (no waits between tries for an address being typed in).
    assert r.json()["detail"] == "Couldn't reach Arcadarr at that address. Nothing was saved."
    assert connections.get("arcadarr").url == ARC_URL


def test_the_page_wins_over_the_environment(admin_client, apps, monkeypatch):
    monkeypatch.setattr(settings, "arcadarr_url", "http://arcadarr.test:9999/")
    monkeypatch.setattr(settings, "arcadarr_api_key", "from-the-environment")
    assert admin_client.get("/api/connections").json()["arcadarr"] == {
        "url": "http://arcadarr.test:9999",
        "url_from": "env",
        "key_set": True,
        "key_from": "env",
        "ready": True,
    }
    admin_client.put("/api/connections/arcadarr", json={"url": ARC_URL, "api_key": ARC_KEY})
    assert connections.get("arcadarr") == connections.Conn(ARC_URL, ARC_KEY, "page", "page")
    # Forgetting it falls back to the environment.
    body = admin_client.delete("/api/connections/arcadarr").json()
    assert body["arcadarr"]["url_from"] == "env" and body["arcadarr"]["key_from"] == "env"


def test_paste_the_requestarr_key(app, admin_client, apps):
    _, req = apps
    r = admin_client.put("/api/connections/requestarr", json={"url": REQ_URL, "api_key": REQ_KEY})
    assert r.status_code == 200, r.text
    assert r.json()["detail"] == (
        "Requestarr 0.9.0 answered and took the key. "
        "You aren't linked to a Requestarr profile yet; link yourself on Users. Saved."
    )
    assert requesting.configured() is True
    assert admin_client.post("/api/data/requestarr/check").json()["ok"] is True
    assert REQ_KEY not in admin_client.get("/api/connections").text
    body = admin_client.delete("/api/connections/requestarr").json()
    assert body["requestarr"] == NOT_SET
    assert requesting.configured() is False


def test_requestarr_without_its_service_api(admin_client, apps):
    _, req = apps
    req.handle = lambda request: httpx.Response(404, json={"detail": "Not Found"})
    r = admin_client.put("/api/connections/requestarr", json={"url": REQ_URL, "api_key": REQ_KEY})
    assert r.status_code == 400
    assert "no service API" in r.json()["detail"]


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"api_key": ARC_KEY}, "Give Arcadarr's address and its key."),
        ({"url": "arcadarr.test:6502", "api_key": ARC_KEY}, "The address should look like"),
        ({"url": ARC_URL, "api_key": "has a space"}, "That doesn't look like a key"),
        ({"url": ARC_URL + "/?x=1", "api_key": ARC_KEY}, "The address should look like"),
    ],
)
def test_what_it_turns_down(admin_client, apps, body, detail):
    r = admin_client.put("/api/connections/arcadarr", json=body)
    assert r.status_code == 422
    assert r.json()["detail"].startswith(detail)
    assert sum(apps[0].calls.values()) == 0


def test_the_wikimedia_contact(admin_client, apps, monkeypatch):
    monkeypatch.setattr(settings, "contact", None)
    assert admin_client.get("/api/connections").json()["contact"] == {"value": None, "from": None}
    assert admin_client.get("/api/data/status").json()["contact_set"] is False
    r = admin_client.put("/api/connections/contact", json={"contact": "not an address"})
    assert r.status_code == 422
    r = admin_client.put("/api/connections/contact", json={"contact": "  vault-owner@example.invalid "})
    assert r.json()["contact"] == {"value": "vault-owner@example.invalid", "from": "page"}
    assert "(vault-owner@example.invalid; " in net.user_agent()
    assert admin_client.get("/api/data/status").json()["contact_set"] is True
    # Clearing it falls back to THEVAULT_CONTACT.
    monkeypatch.setattr(settings, "contact", "env-owner@example.invalid")
    assert admin_client.put("/api/connections/contact", json={"contact": ""}).json()["contact"] == {
        "value": "env-owner@example.invalid",
        "from": "env",
    }


@pytest.mark.parametrize("service", ["arcadarr", "requestarr"])
def test_a_saved_key_never_follows_a_new_address(admin_client, apps, monkeypatch, service):
    """An admin who changes only the address must paste the key again: the
    new address is never called, and never with the saved key."""
    url, key = (ARC_URL, ARC_KEY) if service == "arcadarr" else (REQ_URL, REQ_KEY)
    assert (
        admin_client.put(f"/api/connections/{service}", json={"url": url, "api_key": key}).status_code == 200
    )

    seen = []
    inner = net.TRANSPORT

    def record(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), dict(request.headers)))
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
    same = url.rstrip("/") + "/"
    r = admin_client.put(f"/api/connections/{service}", json={"url": same})
    assert r.status_code == 200, r.text
    assert all(".test" in u for u, _ in seen)


@pytest.mark.parametrize("service", ["arcadarr", "requestarr"])
def test_check_and_save_tries_a_wrong_address_once(admin_client, apps, monkeypatch, service):
    """No retries with waits for an address being typed in (part C)."""
    tries = []

    def down(request):
        tries.append(request.url.path)
        raise httpx.ConnectError("refused", request=request)

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(down))
    waits = []
    monkeypatch.setattr(net, "sleep", waits.append)
    name = service.capitalize()
    url, key = (ARC_URL, ARC_KEY) if service == "arcadarr" else (REQ_URL, REQ_KEY)
    r = admin_client.put(f"/api/connections/{service}", json={"url": url, "api_key": key})
    assert r.status_code == 400
    assert r.json()["detail"] == f"Couldn't reach {name} at that address. Nothing was saved."
    assert len(tries) == 1 and waits == []


@pytest.mark.parametrize(
    "address",
    [
        "http://169.254.169.254",
        "http://2852039166",
        "http://0xa9fea9fe:80",
        "http://[::ffff:169.254.169.254]",
        "http://[fd00:ec2::254]",
        "http://metadata.google.internal",
    ],
)
def test_a_cloud_servers_settings_address_is_turned_down(admin_client, apps, address):
    for service in ("arcadarr", "requestarr"):
        r = admin_client.put(f"/api/connections/{service}", json={"url": address, "api_key": ARC_KEY})
        assert r.status_code == 422 and "cloud server" in r.json()["detail"], address
    r = admin_client.post("/api/me/import/romm", json={"address": address, "token": "a" * 20})
    assert r.status_code == 422 and "cloud server" in r.json()["detail"]
