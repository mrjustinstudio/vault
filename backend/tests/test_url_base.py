"""The Vault under a sub-path (THEVAULT_URL_BASE), behind a reverse proxy."""

import re
from collections import Counter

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


# The URL base written twice (or more, or in another spelling) must never get
# past sign-in: in another app the sign-in check read the path before the
# base was taken off a second time (security-and-quality-pass, Dec 30).
TWICE = (
    "/vault/vault",
    "/vault/vault/vault",
    "/vault//vault",
    "/vault/",
    "/VAULT/vault",
    "/vault/./vault",
    "/vault/%76ault",
)


def _blocked(r) -> bool:
    """Not an answer from a route: sign-in asked for, nothing there, or the web page."""
    if "text/html" in r.headers.get("content-type", ""):
        return True
    if r.status_code in (401, 403, 405, 307, 308):
        return True
    # A route's own 404 ("No such game") would mean it ran; only the plain one is fine.
    return r.status_code == 404 and r.json().get("detail") == "Not Found"


def test_the_url_base_twice_never_gets_past_sign_in(site):
    paths = site.app.openapi()["paths"]
    asked, seen, leaks = Counter(), 0, []
    for path, ops in paths.items():
        if not path.startswith("/api") or re.search("restart|shutdown", path):
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        for method in ops:
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            body = {} if method in ("get", "delete") else {"json": {}}
            once = site.request(method, "/vault" + url, **body).status_code
            asked[once] += 1
            if once not in (401, 403):
                continue  # open to everyone (health, sign-in, setup) or the body is checked first
            seen += 1
            # A proxy that strips the base reaches the same routes, still signed out.
            if site.request(method, url, **body).status_code not in (401, 403):
                leaks.append((method, url))
            for twice in TWICE:
                r = site.request(method, "http://testserver" + twice + url, **body)
                if not _blocked(r):
                    leaks.append((method, twice + url, r.status_code))
    # Nearly every route needs sign-in, so a test that checks only a few has gone wrong.
    assert seen >= 60, asked
    assert leaks == []
