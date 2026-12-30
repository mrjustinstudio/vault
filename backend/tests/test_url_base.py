"""The Vault under a sub-path (THEVAULT_URL_BASE), behind a reverse proxy."""

import pytest

from thevault import main, urlbase
from thevault.config import settings
from thevault.services import igdb

from .conftest import client_for, setup_form

PAGE = (
    '<!doctype html><html lang="en"><head><meta charset="UTF-8" /><base href="/" />'
    '<link rel="icon" href="./favicon.svg" /><title>The Vault</title>'
    '<script type="module" src="./assets/app.js"></script></head><body></body></html>'
)


def built_site(folder):
    (folder / "index.html").write_text(PAGE, encoding="utf-8")
    (folder / "assets").mkdir()
    (folder / "assets" / "app.js").write_text("console.log('vault')", encoding="utf-8")
    (folder / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")


@pytest.fixture
def site(tmp_path, monkeypatch):
    built_site(tmp_path)
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    monkeypatch.setattr(settings, "url_base", "/vault/")
    with client_for(main.create_app()) as c:
        yield c


def test_the_setting_is_tidied_and_checked():
    assert urlbase.normalize("") == urlbase.normalize("/") == urlbase.normalize(None) == ""
    assert urlbase.normalize("vault") == urlbase.normalize(" /vault/ ") == "/vault"
    assert urlbase.normalize("/apps/the-vault_2") == "/apps/the-vault_2"
    for bad in ("/my vault", "/../vault", "https://example.com/vault", "/vault?x=1", "/a/./b"):
        with pytest.raises(ValueError, match="THEVAULT_URL_BASE"):
            urlbase.normalize(bad)


def test_a_bad_setting_stops_the_start(monkeypatch):
    monkeypatch.setattr(settings, "url_base", "/my vault")
    with pytest.raises(ValueError, match="THEVAULT_URL_BASE"):
        main.create_app()


def test_pages_files_and_the_api_answer_under_the_sub_path(site):
    home = site.get("/vault/")
    assert home.status_code == 200
    assert home.text.count("<base ") == 1 and '<base href="/vault/" />' in home.text
    deep = site.get("/vault/settings/connections")
    assert deep.status_code == 200 and '<base href="/vault/" />' in deep.text
    missing = site.get("/vault/no-such-page")
    assert missing.status_code == 404 and '<base href="/vault/" />' in missing.text
    # Asked for by name, the page still gets the sub-path.
    assert '<base href="/vault/" />' in site.get("/vault/index.html").text

    assert site.get("/vault/assets/app.js").text == "console.log('vault')"
    assert site.get("/vault/favicon.svg").headers["content-type"].startswith("image/svg+xml")
    assert site.get("/vault/api/system/health").json()["ok"] is True
    closed = site.get("/vault/api/connections")
    assert closed.status_code == 401 and closed.headers["cache-control"] == "no-store"

    bare = site.get("/vault?x=1", follow_redirects=False)
    assert bare.status_code == 308 and bare.headers["location"] == "/vault/?x=1"


def test_a_proxy_that_strips_the_sub_path_reaches_the_same_pages(site):
    # Also the container's own address, which Docker's health check uses.
    assert site.get("/api/system/health").json()["ok"] is True
    page = site.get("/consoles")
    assert page.status_code == 200 and '<base href="/vault/" />' in page.text
    assert site.get("/assets/app.js").status_code == 200
    assert site.get("/api/connections").headers["cache-control"] == "no-store"


def test_sign_in_redirects_and_links_carry_the_sub_path(site):
    r = site.post("/vault/api/auth/setup", json=setup_form())
    assert r.status_code == 200, r.text
    assert "Path=/vault;" in r.headers["set-cookie"] or r.headers["set-cookie"].endswith("Path=/vault")
    # The browser sends the cookie back under the sub-path.
    assert site.get("/vault/api/auth/status").json()["user"]["username"] == "Boss"

    docs = site.get("/vault/docs", follow_redirects=False)
    assert docs.headers["location"] == "/vault/openapi.json"
    assert site.get("/vault/openapi.json").json()["servers"] == [{"url": "/vault"}]

    assert site.get("/vault/api/system/overview").json()["url_base"] == "/vault"
    assert igdb.picture_link("cover_big", "co1abc") == "/vault/api/pictures/igdb/cover_big/co1abc.jpg"

    out = site.post("/vault/api/auth/logout")
    assert "Path=/vault" in out.headers["set-cookie"]
    assert site.get("/vault/api/auth/status").json()["user"] is None


def test_without_a_sub_path_everything_stays_at_the_root(tmp_path, monkeypatch):
    built_site(tmp_path)
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    with client_for(main.create_app()) as c:
        assert '<base href="/" />' in c.get("/consoles").text
        r = c.post("/api/auth/setup", json=setup_form())
        assert "Path=/;" in r.headers["set-cookie"] or r.headers["set-cookie"].endswith("Path=/")
        assert c.get("/docs", follow_redirects=False).headers["location"] == "/openapi.json"
        assert "servers" not in c.get("/openapi.json").json()
        assert c.get("/api/system/overview").json()["url_base"] is None
        assert c.get("/vault/").status_code == 404
    assert igdb.picture_link("cover_big", "co1abc") == "/api/pictures/igdb/cover_big/co1abc.jpg"
