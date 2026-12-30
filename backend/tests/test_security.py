"""What a visitor who hasn't signed in can reach, and the switch from root
to a plain user inside Docker."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute, iter_route_contexts

from thevault import privileges

from .conftest import client_for, make_user, sign_in

# The only API routes that answer before sign-in.
OPEN = {
    ("GET", "/api/system/health"),
    ("GET", "/api/auth/status"),
    ("POST", "/api/auth/setup"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
}


def _routes(app):
    for ctx in iter_route_contexts(app.routes):
        if isinstance(ctx.original_route, APIRoute) and (ctx.path or "").startswith("/api/"):
            for method in sorted(set(ctx.methods or ()) - {"HEAD", "OPTIONS"}):
                yield method, ctx.path


def test_every_other_api_route_needs_sign_in(app, admin_client):
    seen = set(_routes(app))
    assert OPEN <= seen and len(seen) > 30  # the walk found every route
    with client_for(app) as visitor:
        for method, path in sorted(seen - OPEN):
            url = re.sub(r"\{[^}]+\}", "1", path)
            r = visitor.request(method, url, json={})
            assert r.status_code == 401, f"{method} {path} answered {r.status_code} before sign-in"


def test_admin_routes_are_marked_and_refuse_members(app, admin_client):
    # The API description marks each admin route from the route's own guard; the
    # quality checks then ask a member for each one on the running image.
    spec = admin_client.get("/openapi.json").json()
    ops = [(m, p, op) for p, item in spec["paths"].items() for m, op in item.items()]
    marked = {(m.upper(), p) for m, p, op in ops if op.get("x-admin-only")}
    assert {
        ("GET", "/api/users"),
        ("POST", "/api/backups/{name}/restore"),
        ("PUT", "/api/settings"),
    } <= marked
    assert ("GET", "/api/consoles") not in marked and ("PUT", "/api/me/language") not in marked
    make_user(admin_client, "member", "first password 1", must_change_password=False)
    member = sign_in(app, "member", "first password 1")
    # Only what's asked: a member's own POSTs (sign out, delete my profile) would end the walk.
    for method, path, op in ops:
        url = re.sub(r"\{[^}]+\}", "1", path)
        if op.get("x-admin-only"):
            r = member.request(method.upper(), url, json={})
            assert r.status_code == 403, f"{method} {path} answered {r.status_code} to a member"
        elif method == "get" and op.get("security"):
            r = member.get(url)
            assert r.status_code not in (401, 403), f"{method} {path} answered {r.status_code} to a member"


def test_setup_closes_once_there_is_an_admin(app, admin_client):
    with client_for(app) as visitor:
        r = visitor.post("/api/auth/setup", json={"username": "Intruder", "password": "another long one"})
        assert r.status_code in (403, 409)


def test_the_shipped_compose_file_trusts_no_proxy_and_only_pulls():
    compose = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text(encoding="utf-8")
    lines = [line.split("#", 1)[0] for line in compose.splitlines()]
    # Trusting a whole Docker range would let Docker's gateway speak for any visitor.
    assert not any("THEVAULT_TRUSTED_PROXIES" in line for line in lines)
    # A stranger saves only this file, so there is nothing to build from.
    assert not any(line.strip().startswith("build:") for line in lines)


def test_a_release_tag_makes_the_release_and_moves_tags_after_signing():
    release = (Path(__file__).resolve().parents[2] / ".github/workflows/release.yml").read_text(
        encoding="utf-8"
    )
    # A hyphen in the tag (v1.0.0-rc1) makes a pre-release.
    assert 'case "$version" in *-*) final=false ;; *) final=true ;; esac' in release
    # Which tags move is decided by scripts/image_tags.py from every version tag.
    assert "python3 scripts/image_tags.py \"$version\" $(git tag -l 'v*')" in release
    # Releases queue, so each one sees the tags of the one before it.
    assert "  group: ${{ github.workflow }}\n  cancel-in-progress: false" in release
    # Image tags have no "v": the git tag name is used only for the GitHub release.
    for line in release.splitlines():
        if "${IMAGE}:" in line or "image }}:" in line:
            assert "GITHUB_REF_NAME" not in line and "github.ref_name" not in line, line
    # The other tags move in one step, after the signature, to the signed digest.
    lines = [line.strip() for line in release.splitlines()]
    moved = [i for i, line in enumerate(lines) if '--tag "${IMAGE}:${tag}"' in line]
    assert len(moved) == 1
    assert lines.index("- name: Sign the image") < lines.index("- name: Move the other tags") < moved[0]
    assert 'docker buildx imagetools create --tag "${IMAGE}:${tag}" "${IMAGE}@${DIGEST}"' in release
    assert not any(':latest"' in line for line in lines)
    # The workflow makes the GitHub release itself, marked to match.
    assert "github-release:" in release and "needs: [check, manifest]" in release
    assert "flags=(--latest --prerelease=false)" in release
    assert "flags=(--prerelease --latest=false)" in release
    assert "flags=(--latest=false --prerelease=false)" in release
    assert "--notes-file notes.md" in release and "CHANGELOG.md" in release


def _image_tags():
    import importlib.util

    script = Path(__file__).resolve().parents[2] / "scripts" / "image_tags.py"
    spec = importlib.util.spec_from_file_location("image_tags", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.tags


@pytest.mark.parametrize(
    ("version", "released", "expected"),
    [
        # The first stable, and the first release of all (the git tag keeps its v).
        ("1.0.0", ["v0.9.0", "v1.0.0-beta.1", "v1.0.0"], ["1.0.0", "1.0", "1", "latest", "beta"]),
        ("v0.9.0", ["v0.9.0"], ["0.9.0", "0.9", "0", "latest", "beta"]),
        # A beta moves only :beta.
        ("1.1.0-beta.1", ["v0.9.0", "v1.0.0"], ["1.1.0-beta.1", "beta"]),
        ("1.1.0-beta.10", ["v1.1.0-beta.9", "v1.1.0-beta.2"], ["1.1.0-beta.10", "beta"]),
        # A stable after its own betas takes :beta back.
        ("1.1.0", ["v1.0.0", "v1.1.0-beta.1", "v1.1.0-beta.2"], ["1.1.0", "1.1", "1", "latest", "beta"]),
        # An older fix moves nothing a newer release holds.
        ("0.9.1", ["v0.9.0", "v1.0.0"], ["0.9.1", "0.9", "0"]),
        ("1.0.1", ["v1.0.0", "v1.1.0"], ["1.0.1", "1.0"]),
        ("1.1.1", ["v1.1.0", "v1.2.0-beta.1"], ["1.1.1", "1.1", "1", "latest"]),
        # An old beta after a newer stable leaves :beta where it is.
        ("1.0.0-beta.3", ["v1.0.0"], ["1.0.0-beta.3"]),
        # Tags that aren't versions are ignored.
        ("1.0.0", ["nightly", "v1.0.0"], ["1.0.0", "1.0", "1", "latest", "beta"]),
    ],
)
def test_which_image_tags_a_release_moves(version, released, expected):
    assert _image_tags()(version, released) == expected


def test_a_release_has_a_parts_list_and_a_signature_from_pinned_tools():
    release = (Path(__file__).resolve().parents[2] / ".github/workflows/release.yml").read_text(
        encoding="utf-8"
    )
    # The parts list: Docker's scanner, pinned to one exact image by digest.
    assert re.search(r"sbom: generator=docker/buildkit-syft-scanner:[\d.]+@sha256:[0-9a-f]{64}\n", release)
    # The signature: GitHub's action pinned to a full commit, signing the image's digest.
    assert re.search(r"uses: actions/attest-build-provenance@[0-9a-f]{40} # v\d", release)
    assert "subject-digest: ${{ steps.manifest.outputs.digest }}" in release
    assert "push-to-registry: true" in release
    assert "id-token: write" in release and "attestations: write" in release
    # Missing: a full release stops there; a pre-release only warns.
    assert "continue-on-error: ${{ needs.check.outputs.final != 'true' }}" in release
    # Both files go on the release when they can be read.
    assert "{{ json .SBOM }}" in release and "{{ json .Provenance }}" in release
    assert (
        'for f in "the-vault-${VERSION}-provenance.json" "the-vault-${VERSION}-amd64.spdx.json"'
        ' "the-vault-${VERSION}-arm64.spdx.json"; do' in release
    )
    # Each parts list is one platform's own SPDX document.
    assert "'.[$p].SPDX | select(.spdxVersion != null)'" in release

    # Every other action is a version tag of GitHub's or Docker's own actions.
    for used in re.findall(r"uses: (\S+)", release):
        assert used.split("/")[0] in {"actions", "docker"}, used


def test_the_api_description_in_docs_matches_the_code():
    import importlib.util

    script = Path(__file__).resolve().parents[1] / "scripts" / "openapi.py"
    spec = importlib.util.spec_from_file_location("openapi_script", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.FILE.read_text(encoding="utf-8") == module.text(), (
        "docs/openapi.json is out of date: run python scripts/openapi.py"
    )


@pytest.mark.parametrize("path", ["/openapi.json", "/docs", "/redoc"])
def test_api_description_needs_sign_in(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 401
    assert "paths" not in r.text


def test_api_description_for_signed_in_profiles(admin_client):
    r = admin_client.get("/openapi.json")
    assert r.status_code == 200
    body = r.json()
    assert body["info"]["title"] == "The Vault" and "/api/consoles" in body["paths"]
    for page in ("/docs", "/redoc"):
        r = admin_client.get(page, follow_redirects=False)
        assert r.status_code == 307 and r.headers["location"] == "/openapi.json"


def test_headers_on_the_web_page_too(client):
    r = client.get("/settings")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "same-origin"
    csp = r.headers["Content-Security-Policy"]
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp and "frame-ancestors 'none'" in csp
    policy = r.headers["Permissions-Policy"]
    assert "camera=()" in policy and "microphone=()" in policy and "geolocation=()" in policy
    assert r.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert r.headers["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert r.headers["Cross-Origin-Resource-Policy"] == "same-origin"


def test_the_start_problem_page_allows_only_its_own_style():
    import base64
    import hashlib
    import re

    from thevault import problem_page
    from thevault.migrations import StartProblem

    html = problem_page.render(StartProblem("It was made by a newer version.", ["Update."]))
    style = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    assert f"style-src 'sha256-{digest}'" in problem_page.CSP
    assert "unsafe-inline" not in problem_page.CSP and "script-src" not in problem_page.CSP


# --- Docker: root hands the data folder over, then becomes PUID:PGID ---


class FakeOs:
    """Stands in for the Linux-only calls, and records what was done."""

    def __init__(self, monkeypatch, euid=0, owners=None, fail=()):
        self.euid = euid
        self.owners = owners if owners is not None else {}
        self.fail = set(fail)
        self.calls: list[tuple] = []
        monkeypatch.setattr(privileges.os, "geteuid", lambda: self.euid, raising=False)
        monkeypatch.setattr(
            privileges.os, "setgroups", lambda g: self.calls.append(("setgroups", g)), raising=False
        )
        monkeypatch.setattr(
            privileges.os, "setgid", lambda g: self.calls.append(("setgid", g)), raising=False
        )
        monkeypatch.setattr(privileges.os, "setuid", self._setuid, raising=False)
        monkeypatch.setattr(privileges.os, "access", lambda p, mode: True)
        monkeypatch.setattr(privileges, "_owner", lambda p: self.owners.get(Path(p).name, (0, 0)))
        monkeypatch.setattr(privileges, "_chown", self._chown)

    def _setuid(self, uid):
        self.calls.append(("setuid", uid))
        self.euid = uid

    def _chown(self, path, uid, gid):
        if Path(path).name in self.fail:
            raise PermissionError("Operation not permitted")
        self.calls.append(("chown", Path(path).name, uid, gid))
        self.owners[Path(path).name] = (uid, gid)

    def chowned(self):
        return sorted(c[1] for c in self.calls if c[0] == "chown")

    def switched(self):
        return [c for c in self.calls if c[0] != "chown"]


@pytest.fixture
def data(tmp_path):
    folder = tmp_path / "data"
    (folder / "pictures" / "igdb").mkdir(parents=True)
    (folder / "vault.db").write_bytes(b"")
    (folder / "pictures" / "igdb" / "co1.jpg").write_bytes(b"")
    return folder


def test_root_hands_an_old_root_folder_over_then_drops(monkeypatch, data, capsys):
    monkeypatch.setenv("PUID", "1026")
    monkeypatch.setenv("PGID", "100")
    fake = FakeOs(monkeypatch)
    privileges.drop_root(data)
    assert fake.chowned() == ["co1.jpg", "data", "igdb", "pictures", "vault.db"]
    assert all(c[2:] == (1026, 100) for c in fake.calls if c[0] == "chown")
    # Groups first, then the group, then the user: after setuid there's no way back.
    assert fake.switched() == [("setgroups", []), ("setgid", 100), ("setuid", 1026)]
    assert "gave 5 files and folders" in capsys.readouterr().err


def test_a_folder_already_theirs_is_left_alone(monkeypatch, data):
    monkeypatch.setenv("PUID", "1000")
    monkeypatch.setenv("PGID", "1000")
    mine = {name: (1000, 1000) for name in ("data", "pictures", "igdb", "vault.db", "co1.jpg")}
    fake = FakeOs(monkeypatch, owners=mine)
    privileges.drop_root(data)
    assert fake.chowned() == []
    assert fake.switched() == [("setgroups", []), ("setgid", 1000), ("setuid", 1000)]


def test_a_root_owned_file_on_the_first_level_is_found(monkeypatch, data):
    """reset-password run as root by an older image left vault.db to root."""
    monkeypatch.setenv("PUID", "1000")
    owners = {name: (1000, 1000) for name in ("data", "pictures", "igdb", "co1.jpg")}
    fake = FakeOs(monkeypatch, owners=owners)
    privileges.drop_root(data)
    assert fake.chowned() == ["vault.db"]
    assert ("setgid", 1000) in fake.calls  # PGID defaults to PUID


@pytest.mark.parametrize(
    "euid, env",
    [
        (1000, {"PUID": "1000"}),  # started as a user already (user: in compose)
        (0, {}),  # outside Docker: no PUID
        (0, {"PUID": "0"}),  # asked to stay root
    ],
)
def test_nothing_changes(monkeypatch, data, euid, env):
    monkeypatch.delenv("PUID", raising=False)
    monkeypatch.delenv("PGID", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    fake = FakeOs(monkeypatch, euid=euid)
    privileges.drop_root(data)
    assert fake.calls == []


def test_windows_has_no_root_to_drop(monkeypatch, data):
    monkeypatch.setenv("PUID", "1000")
    monkeypatch.delattr(privileges.os, "geteuid", raising=False)
    privileges.drop_root(data)  # no error


@pytest.mark.parametrize("value", ["abc", "-5"])
def test_a_bad_puid_stops_with_a_clear_message(monkeypatch, data, value):
    monkeypatch.setenv("PUID", value)
    FakeOs(monkeypatch)
    with pytest.raises(SystemExit, match="PUID"):
        privileges.drop_root(data)


def test_a_file_that_wont_change_hands_is_reported(monkeypatch, data, capsys):
    monkeypatch.setenv("PUID", "1000")
    fake = FakeOs(monkeypatch, fail={"co1.jpg"})
    privileges.drop_root(data)
    assert "co1.jpg" not in fake.chowned() and "vault.db" in fake.chowned()
    assert "couldn't give" in capsys.readouterr().err
    assert ("setuid", 1000) in fake.calls


def test_stops_when_the_folder_still_isnt_writable(monkeypatch, data):
    monkeypatch.setenv("PUID", "1000")
    FakeOs(monkeypatch)
    monkeypatch.setattr(privileges.os, "access", lambda p, mode: False)
    with pytest.raises(SystemExit, match="can't write"):
        privileges.drop_root(data)


def test_every_command_drops_root_first(monkeypatch):
    """The server and reset-password both start by dropping root, before
    anything opens the database."""
    from thevault import main

    order = []
    monkeypatch.setattr(main, "drop_root", lambda d: order.append("drop"))
    monkeypatch.setattr(main, "reset_password", lambda name: order.append("reset") or 0)
    monkeypatch.setattr("sys.argv", ["thevault", "reset-password", "Boss"])
    with pytest.raises(SystemExit):
        main.run()
    assert order == ["drop", "reset"]


def test_tests_security_checks_and_releases_run_on_the_same_runner_and_node():
    # A release must never meet a machine the tests didn't: one runner and one exact
    # Node everywhere, apart from test.yml's frontend-newest job, which runs on the
    # newest runner and Node 26 on purpose, so a newer machine shows up there first.
    flows = Path(__file__).resolve().parents[2] / ".github/workflows"
    runners, nodes = set(), set()
    for name in ("test.yml", "security.yml", "release.yml", "quality.yml"):
        text = (flows / name).read_text(encoding="utf-8")
        if name == "test.yml":
            newest = text.split("  frontend-newest:\n", 1)[1].split("\n  docker:\n", 1)[0]
            assert "runs-on: ubuntu-latest" in newest and "check-latest: true" in newest
            text = text.replace(newest, "")
        runners |= set(re.findall(r"runs-on: (\S+)", text))
        nodes |= set(re.findall(r"node-version: '([^']+)'", text))
    assert runners == {"ubuntu-24.04"}
    assert len(nodes) == 1 and re.fullmatch(r"\d+\.\d+\.\d+", next(iter(nodes))), nodes


def test_quality_checks_only_read_and_use_pinned_tools():
    flows = Path(__file__).resolve().parents[2] / ".github/workflows"
    text = (flows / "quality.yml").read_text(encoding="utf-8")
    # Every action at a full commit, with its version beside it.
    uses = re.findall(r"uses: (\S+)(.*)", text)
    assert uses and all(re.search(r"@[0-9a-f]{40}$", u) and re.match(r" # v\d", note) for u, note in uses), (
        uses
    )
    # Every tool image at a digest.
    images = re.findall(r"(?:ghcr\.io|semgrep)/\S+", text)
    assert images and all(re.search(r":[\w.]+@sha256:[0-9a-f]{64}$", i) for i in images), images
    # It can only read; no job asks for more.
    assert "permissions:\n  contents: read\n" in text and text.count("permissions:") == 1
    assert "persist-credentials: false" in text and "secrets." not in text
    # The tools for the browser checks come from a lockfile, outside the app.
    assert text.count("npm ci --ignore-scripts") == 2 and "schemathesis==" in text


# Routes the walk below leaves out: they end its own sign-in, delete its
# profile, restart the server, start a reading of outside data or ask GitHub.
WALK_SKIPS = {
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/logout-everywhere"),
    ("DELETE", "/api/auth/sign-ins/{sign_in_id}"),
    ("POST", "/api/me/delete"),
    ("POST", "/api/system/restart"),
    ("POST", "/api/data/{source}/refresh"),
    ("POST", "/api/system/update/check"),
}
ODD = ("1", "0", "-1", "x", "%2e%2e", "9" * 25)


def test_no_route_answers_500_to_odd_values(app, admin_client):
    """Every API route, as an admin and as a member, with odd path values
    and an empty or wrong-shaped body: nothing answers 500 or above."""
    make_user(admin_client, "member", "first password 1", must_change_password=False)
    member = sign_in(app, "member", "first password 1")
    seen = sorted(set(_routes(app)) - OPEN - WALK_SKIPS)
    assert len(seen) > 60
    bad = []
    for who, c in (("member", member), ("admin", admin_client)):
        for method, path in seen:
            for value in ODD:
                url = re.sub(r"\{[^}]+\}", value, path)
                for body in ({}, [], {"x": "y" * 300}):
                    r = c.request(method, url, json=body)
                    if r.status_code >= 500:
                        bad.append(f"{who} {method} {url} {body!r:.20} -> {r.status_code}")
                if method == "GET":
                    break
    assert bad == []
    assert member.get("/api/me/games").status_code == 200
    assert admin_client.get("/api/users").status_code == 200


def test_changes_sent_from_another_site_are_refused(admin_client):
    """The other apps on the same server name are "same-site", so the browser
    sends the sign-in cookie with their requests: a change the browser says
    came from another site (or a sibling one) is refused before it runs."""

    def share(fetch_site=None, **headers):
        if fetch_site:
            headers["Sec-Fetch-Site"] = fetch_site
        return admin_client.put("/api/me/share-ratings", json={"on": True}, headers=headers)

    for where in ("cross-site", "same-site"):
        r = share(where)
        assert r.status_code == 403 and "another site" in r.json()["detail"]
        assert admin_client.post("/api/auth/logout", headers={"Sec-Fetch-Site": where}).status_code == 403
    # The Vault's own page, a typed address, and clients that don't say.
    for where in ("same-origin", "none", None):
        assert share(where).status_code == 200
    # Reading is fine from anywhere (another site's page can't see the answer).
    assert admin_client.get("/api/api-keys", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200
    # An API key in a header can't come from another site's page.
    r = admin_client.post("/api/api-keys", json={"name": "script"})
    assert r.status_code == 201, r.text
    r = admin_client.put(
        "/api/me/share-ratings",
        json={"on": False},
        headers={"X-Api-Key": r.json()["key"], "Sec-Fetch-Site": "cross-site"},
    )
    assert r.status_code == 200, r.text


def test_api_answers_run_nothing_and_https_is_kept(app, admin_client):
    """Part C: an API answer opened in a tab runs nothing; over https the
    browser is told to keep using https; a NUL in an address is a 404."""
    from fastapi.testclient import TestClient

    from thevault.main import asgi_app

    r = admin_client.get("/api/consoles")
    assert r.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'; sandbox"
    assert "Strict-Transport-Security" not in r.headers
    page = admin_client.get("/settings")
    assert "script-src 'self'" in page.headers["Content-Security-Policy"]
    with TestClient(asgi_app("127.0.0.1"), client=("127.0.0.1", 50000)) as c:
        r = c.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert r.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert c.get("/%00").status_code == 404
