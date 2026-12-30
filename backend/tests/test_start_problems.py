"""When The Vault can't open its database (a newer version's, or an upgrade
that failed) it stays up and says so on every page, instead of stopping."""

import sqlite3

from thevault import __version__, migrations
from thevault.config import settings
from thevault.db import engine

from .conftest import client_for


def make_newer() -> None:
    engine.dispose()
    con = sqlite3.connect(engine.url.database)
    con.execute(f"PRAGMA user_version = {migrations.LATEST + 1}")
    con.commit()
    con.close()


def test_a_newer_database_shows_a_plain_page_and_is_left_alone(app):
    make_newer()
    with client_for(app) as c:
        for address in ("/", "/settings/status", "/consoles/nes"):
            r = c.get(address)
            assert r.status_code == 503
            assert "text/html" in r.headers["content-type"]
            assert "This database is from a newer version of The Vault" in r.text
            assert f"only knows up to schema {migrations.LATEST}" in r.text
            # Its own CSP: nothing but its one style block; nothing about the server's folders.
            assert r.headers["content-security-policy"].startswith("default-src 'none'; style-src 'sha256-")
            assert r.headers["x-frame-options"] == "DENY"
            assert str(settings.data_dir) not in r.text

        health = c.get("/api/system/health")
        assert health.status_code == 503
        assert health.json() == {"ok": False, "version": __version__}

        api = c.get("/api/consoles")
        assert api.status_code == 503
        assert "newer version" in api.json()["detail"]
        assert c.post("/api/auth/setup", json={}).status_code == 503
        # Only the title for the API: anyone can ask it.
        assert "schema" not in api.json()["detail"]

    assert migrations.version_of(engine.url.database) == migrations.LATEST + 1


def test_a_failed_upgrade_backup_shows_its_own_page(app, monkeypatch):
    from thevault.services import backups

    engine.dispose()
    con = sqlite3.connect(engine.url.database)
    con.execute(f"PRAGMA user_version = {migrations.LATEST - 1}")
    con.commit()
    con.close()

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(backups, "make", full)
    with client_for(app) as c:
        r = c.get("/")
        assert r.status_code == 503
        assert "couldn&#x27;t back up its database" in r.text
        assert "The disk is full." in r.text
    assert migrations.version_of(engine.url.database) == migrations.LATEST - 1


def test_reset_password_says_why_it_cannot_run(capsys):
    from thevault.main import reset_password

    make_newer()
    assert reset_password("Boss") == 1
    assert "newer version" in capsys.readouterr().err
