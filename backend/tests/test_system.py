from thevault import __version__, logbuffer, models
from thevault.main import reset_password

from .conftest import client_for, make_user, setup_form, sign_in


def test_health_is_open(client):
    r = client.get("/api/system/health")
    assert r.status_code == 200 and r.json() == {"ok": True, "version": __version__}
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp


def test_status_names_the_app(admin_client):
    r = admin_client.get("/api/system/status").json()
    assert r["app"] == "The Vault" and r["version"]


def test_one_version_everywhere(admin_client):
    """Settings shows the installed package's version, the one in
    pyproject.toml; the web app's package.json says the same."""
    import json
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    pyproject = (root / "backend" / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1)
    web = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))["version"]
    assert admin_client.get("/api/system/status").json()["version"] == version == web


def test_unknown_api_path_is_404(client):
    assert client.get("/api/nothing-here").status_code == 404


def test_logs_are_for_admins_and_hide_secrets(app, admin_client):
    client_for(app).post("/api/auth/login", json={"username": "Boss", "password": "wrong wrong"})
    import logging

    logging.getLogger("thevault.test").warning("token=abc123secret password=hunter22")
    r = admin_client.get("/api/system/logs", params={"q": "Wrong user name"})
    assert r.status_code == 200
    assert any("Wrong user name" in e["message"] for e in r.json()["entries"])
    text = str(admin_client.get("/api/system/logs").json()["entries"])
    assert "abc123secret" not in text and "hunter22" not in text
    make_user(admin_client, "kid", "first password 1", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/system/logs").status_code == 403
    assert admin_client.get("/api/system/logs", params={"level": "LOUD"}).status_code == 400
    assert admin_client.delete("/api/system/logs").status_code == 200
    assert len(logbuffer.buffer) == 0


def test_reset_password_from_the_host(app, admin_client, capsys):
    from .test_apikeys import with_key

    key = admin_client.post("/api/api-keys", json={"name": "Script"}).json()["key"]
    assert reset_password("nobody") == 1
    assert reset_password("boss") == 0
    out = capsys.readouterr().out
    temp = out.split("Temporary password for boss: ")[1].split()[0]
    c = sign_in(app, "Boss", temp)
    assert c.get("/api/auth/status").json()["user"]["must_change_password"] is True
    assert admin_client.get("/api/system/status").status_code == 401  # old session ended
    with with_key(app, key) as script:
        assert script.get("/api/consoles").status_code == 401  # and the key


def test_site_files_and_icons_are_served_signed_out(tmp_path, monkeypatch):
    """The built site's own files (the favicon, the home-screen icons and
    the app manifest) load before anyone signs in; every other path gets
    the page, and nothing outside the site folder is handed out."""
    from thevault import main

    (tmp_path / "index.html").write_text("<!doctype html><title>The Vault</title>", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (tmp_path / "apple-touch-icon.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "manifest.json").write_text('{"name": "The Vault"}', encoding="utf-8")
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    with client_for(main.create_app()) as c:
        icon = c.get("/favicon.svg")
        assert icon.status_code == 200 and icon.headers["content-type"].startswith("image/svg+xml")
        assert c.get("/apple-touch-icon.png").headers["content-type"] == "image/png"
        manifest = c.get("/manifest.json")
        assert manifest.status_code == 200 and manifest.json() == {"name": "The Vault"}
        page = c.get("/settings/connections")
        assert page.status_code == 200 and "<title>The Vault</title>" in page.text
        assert c.get("/api/connections").status_code == 401
        assert "The Vault" in c.get("/..%2Fpyproject.toml").text


def test_unknown_pages_get_a_real_404(tmp_path, monkeypatch):
    """Every page address gets the app, with 404 when there's no such page.
    A missing console, game, series, company or year is looked up only for
    someone signed in; others aren't told what the catalog holds."""
    from thevault import main
    from thevault.db import SessionLocal

    (tmp_path / "index.html").write_text("<!doctype html><title>The Vault</title>", encoding="utf-8")
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    with SessionLocal() as db:
        nes = models.Console(
            slug="nes",
            name="Nintendo Entertainment System",
            short_name="NES",
            kind="home",
            generation=3,
            maker_name="Nintendo",
        )
        db.add(nes)
        db.flush()
        db.add(
            models.Game(
                console_id=nes.id,
                list_key="tetris",
                slug="tetris",
                title="Tetris",
                sort_title="tetris",
                regions="USA",
                source="nointro",
            )
        )
        db.add(models.Series(wikidata_id="Q1", slug="tetris", name="Tetris"))
        db.add(models.Company(slug="nintendo", name="Nintendo"))
        db.commit()
    with client_for(main.create_app()) as c:
        for page in (
            "/",
            "/timeline",
            "/settings/backups",
            "/settings/status",
            "/system/tasks",
            "/privacy",
            "/system/updates",
            "/system/events",
            "/import",
            "/play",
            "/consoles/",
        ):
            assert c.get(page).status_code == 200, page
        missing = c.get("/no-such-page")
        assert missing.status_code == 404 and "<title>The Vault</title>" in missing.text
        assert c.get("/years/abc").status_code == 404
        assert c.get("/consoles/nope").status_code == 200  # signed out: not told
        assert c.get("/api/nope").status_code == 404
        assert c.post("/api/auth/setup", json=setup_form()).status_code == 200
        found = [
            "/consoles/nes",
            "/consoles/nes/games/tetris",
            "/series/tetris",
            "/companies/nintendo",
            "/years/1985",
        ]
        for page in found:
            assert c.get(page).status_code == 200, page
        gone = [
            "/consoles/nope",
            "/consoles/nes/games/nope",
            "/series/nope",
            "/companies/nope",
            "/years/1200",
        ]
        for page in gone:
            assert c.get(page).status_code == 404, page


def test_every_plain_page_in_the_router_answers_200():
    """A page added to the web app's router must be in web_pages.PLAIN too,
    or the server answers it with 404 (What should we play? once did)."""
    import re
    from pathlib import Path

    from thevault import web_pages

    app_jsx = Path(__file__).resolve().parents[2] / "frontend" / "src" / "App.jsx"
    paths = set(re.findall(r'path="/([^"]*)"', app_jsx.read_text(encoding="utf-8")))
    plain = {p for p in paths if ":" not in p and "*" not in p}
    assert {"mine", "play", "import"} <= plain
    assert plain - web_pages.PLAIN == set()


def test_web_files_are_compressed_and_assets_kept_but_api_answers_are_not(tmp_path, monkeypatch):
    """quality.yml's Lighthouse run: the main script went out uncompressed."""
    from fastapi.testclient import TestClient

    from thevault import main

    script = "export const words = '" + "the vault " * 2000 + "';\n"
    (tmp_path / "index.html").write_text(
        "<!doctype html><title>The Vault</title>" + " " * 2000, encoding="utf-8"
    )
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-AbC123.js").write_bytes(script.encode())
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    with TestClient(main.asgi_app(trusted_proxies=""), client=("192.168.1.5", 50000)) as c:
        asked = {"Accept-Encoding": "gzip"}
        js = c.get("/assets/index-AbC123.js", headers=asked)
        assert js.status_code == 200 and js.headers["content-encoding"] == "gzip"
        assert js.text == script  # the client unpacks it
        assert js.headers["cache-control"] == "public, max-age=31536000, immutable"
        page = c.get("/timeline", headers=asked)
        assert page.headers.get("content-encoding") == "gzip"
        assert "immutable" not in page.headers.get("cache-control", "")
        # Nobody asked: nothing is compressed.
        assert (
            "content-encoding"
            not in c.get("/assets/index-AbC123.js", headers={"Accept-Encoding": "identity"}).headers
        )


def test_api_answers_are_never_compressed():
    import asyncio

    from thevault.main import _WebFilesGZip

    big = b'{"words": "' + b"x" * 5000 + b'"}'

    async def inner(scope, receive, send):
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": big})

    async def call(path):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        scope = {
            "type": "http",
            "path": path,
            "root_path": "",
            "headers": [(b"accept-encoding", b"gzip")],
            "method": "GET",
        }
        await _WebFilesGZip(inner)(scope, receive, send)
        return dict(sent[0]["headers"])

    assert b"content-encoding" not in asyncio.run(call("/api/consoles"))
    assert asyncio.run(call("/openapi.json")).get(b"content-encoding") == b"gzip"
