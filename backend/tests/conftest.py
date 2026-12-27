import os
import shutil
import tempfile

_TMP = tempfile.mkdtemp(prefix="vault-test-")
os.environ["THEVAULT_DATA_DIR"] = _TMP
os.environ["THEVAULT_BACKGROUND_JOBS"] = "false"
os.environ["THEVAULT_CONTACT"] = "owner@example.invalid"

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from thevault import models, passwords, setup_code  # noqa: E402, F401
from thevault.db import Base, engine  # noqa: E402
from thevault.main import create_app  # noqa: E402
from thevault.services import reference, runner  # noqa: E402
from thevault.sources import http as net  # noqa: E402

from .fake_wiki import FakeWiki  # noqa: E402

# Real installs use 600,000 rounds; tests don't need to wait for them.
passwords.ITERATIONS = 1000

HOME = "192.168.1.10"
ADMIN = {"username": "Boss", "password": "correct horse battery"}


def setup_form(**extra) -> dict:
    """The first-admin form, with the setup code the server wrote to its data folder."""
    return {**ADMIN, "setup_code": setup_code.ensure(), **extra}


def _no_network(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"A test tried to reach {request.url.host}")


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    shutil.rmtree(reference.picture_dir(), ignore_errors=True)
    setup_code.clear()
    yield


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No test reaches the internet, waits, or leaves a loader running."""
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(_no_network))
    monkeypatch.setattr(net, "sleep", lambda seconds: None)
    monkeypatch.setattr(runner, "SYNC", True)


@pytest.fixture
def wiki() -> FakeWiki:
    return FakeWiki().install()


@pytest.fixture
def app():
    return create_app()


def client_for(app, ip: str = HOME) -> TestClient:
    return TestClient(app, client=(ip, 50000))


@pytest.fixture
def client(app):
    with client_for(app) as c:
        yield c


@pytest.fixture
def admin_client(client):
    r = client.post("/api/auth/setup", json=setup_form())
    assert r.status_code == 200, r.text
    return client


def make_user(admin, username="kid", password="first password 1", **extra) -> dict:
    r = admin.post("/api/users", json={"username": username, "password": password, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def sign_in(app, username, password, ip: str = HOME) -> TestClient:
    c = client_for(app, ip)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c
