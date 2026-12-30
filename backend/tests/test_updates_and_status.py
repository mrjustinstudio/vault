"""The daily check for a new release, Settings > Status and the open health check."""

from datetime import timedelta

import httpx
import pytest

from thevault import __version__, models
from thevault.db import SessionLocal
from thevault.services import status, updates
from thevault.sources import http as net

from .conftest import client_for, make_user, sign_in


class FakeGitHub:
    """Answers the one URL the check may ask for, and notes what was sent.
    ``tag`` is the newest release; ``extra`` are older ones."""

    def __init__(self, tag="v99.0.0", prerelease=False, fail=False, extra=None, body=None):
        self.tag, self.prerelease, self.fail = tag, prerelease, fail
        self.extra = extra or []
        self.body = body
        self.requests: list[httpx.Request] = []

    @staticmethod
    def release(tag, prerelease=False, draft=False, notes="", url=None):
        return {
            "tag_name": tag,
            "name": f"The Vault {tag}",
            "html_url": url or f"https://github.com/mrjustinstudio/vault/releases/tag/{tag}",
            "published_at": "2027-01-02T03:04:05Z",
            "prerelease": prerelease,
            "draft": draft,
            "body": notes,
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert str(request.url) == updates.RELEASES_URL and request.method == "GET"
        if self.fail:
            raise httpx.ConnectError("offline")
        if self.body is not None:
            return httpx.Response(200, json=self.body)
        return httpx.Response(200, json=[self.release(self.tag, self.prerelease), *self.extra])


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(fake))
    return fake


def test_a_newer_release_is_offered_to_admins(app, admin_client, github):
    assert admin_client.get("/api/system/update").json()["available"] is False
    r = admin_client.post("/api/system/update/check")
    assert r.status_code == 200
    up = r.json()
    assert up["available"] is True and up["current"] == __version__
    assert up["latest"]["version"] == "v99.0.0"
    assert up["latest"]["url"] == "https://github.com/mrjustinstudio/vault/releases/tag/v99.0.0"
    # Nothing but a plain GET: no sign-in, no cookie, the app's name as the User-Agent.
    sent = github.requests[0]
    assert "authorization" not in sent.headers and "cookie" not in sent.headers
    assert sent.headers["user-agent"] == f"TheVault/{__version__}"

    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/system/update").status_code == 403


@pytest.mark.parametrize(
    ("tag", "prerelease"),
    [
        ("v99.0.0-rc1", False),
        ("v99.0.0", True),
        (f"v{__version__}", False),
        ("v0.0.1", False),
        ("nightly", False),
    ],
)
def test_pre_releases_and_older_versions_are_not_offered(admin_client, github, tag, prerelease):
    github.tag, github.prerelease = tag, prerelease
    assert admin_client.post("/api/system/update/check").json()["available"] is False


@pytest.mark.parametrize(
    ("running", "tag", "newer", "same"),
    [
        ("1.2.0-beta.1", "v1.2.0", True, False),  # the full release of the beta you run
        ("1.2.0-beta.1", "v1.1.9", False, False),
        ("1.2.0-beta.1", "v1.3.0", True, False),
        ("1.2.0", "v1.2.0", False, True),
        ("1.2.0", "v1.2.1", True, False),
        ("1.2.0+local", "v1.2.0", False, True),
    ],
)
def test_a_beta_is_told_about_its_full_release(running, tag, newer, same):
    assert updates._newer(tag, running) is newer
    assert updates._same(tag, running) is same


def test_a_server_running_a_beta_is_offered_the_full_release(admin_client, github, monkeypatch):
    monkeypatch.setattr(updates, "__version__", "99.0.0-beta.2")
    up = admin_client.post("/api/system/update/check").json()
    assert up["available"] is True and up["current"] == "99.0.0-beta.2"


def test_offline_is_quiet_and_keeps_the_last_answer(admin_client, github):
    updates.check()
    github.fail = True
    up = admin_client.post("/api/system/update/check").json()
    assert up["available"] is True and up["problem"] == "Couldn't reach GitHub."


def test_every_release_with_its_notes_marks_the_one_running(admin_client, github, monkeypatch):
    # A full release runs here; a beta is in no list of full releases.
    monkeypatch.setattr(updates, "__version__", "1.5.0")
    current = "v1.5.0"
    github.extra = [
        github.release(current, notes="## Fixed\n- Things."),
        github.release("v99.1.0-rc1", notes="pre"),
        github.release("v98.0.0", prerelease=True),
        github.release("v97.0.0", draft=True),
        github.release("v0.0.1", notes="x" * (updates.NOTES_MAX + 50), url="https://evil.example/x"),
    ]
    admin_client.post("/api/system/update/check")
    h = admin_client.get("/api/system/updates").json()
    assert [r["version"] for r in h["releases"]] == ["v99.0.0", current, "v0.0.1"]
    newest, running, oldest = h["releases"]
    assert newest["newer"] is True and newest["running"] is False
    assert running["running"] is True and running["notes"] == "## Fixed\n- Things."
    assert len(oldest["notes"]) == updates.NOTES_MAX and oldest["url"] is None
    assert h["available"] is True and h["latest"]["version"] == "v99.0.0" and "notes" not in h["latest"]


def test_a_reply_that_is_not_a_list_is_a_problem_not_a_crash(admin_client, github):
    github.body = {"message": "rate limited"}
    up = admin_client.post("/api/system/update/check").json()
    assert up["available"] is False and up["problem"] == "GitHub's answer couldn't be read."
    assert admin_client.get("/api/system/updates").json()["releases"] == []


def test_no_releases_listed_when_checking_is_off(admin_client, github):
    updates.check()
    admin_client.put("/api/settings", json={"update_check": "off"})
    h = admin_client.get("/api/system/updates").json()
    assert h["enabled"] is False and h["releases"] == []


def test_the_menu_count_adds_problems_and_a_new_version(app, admin_client, github):
    before = admin_client.get("/api/system/badge").json()
    assert before["update"] is False and before["count"] == before["problems"]
    admin_client.post("/api/system/update/check")
    after = admin_client.get("/api/system/badge").json()
    assert after["update"] is True and after["count"] == after["problems"] + 1
    make_user(admin_client, "kid2", must_change_password=False)
    kid = sign_in(app, "kid2", "first password 1")
    assert kid.get("/api/system/badge").status_code == 403
    assert kid.get("/api/system/updates").status_code == 403


def test_once_a_day_and_never_when_turned_off(admin_client, github, monkeypatch):
    assert updates.check_if_due() is not None
    assert updates.check_if_due() is None
    later = updates.utcnow() + timedelta(hours=25)
    monkeypatch.setattr(updates, "utcnow", lambda: later)
    assert updates.check_if_due() is not None
    assert len(github.requests) == 2

    admin_client.put("/api/settings", json={"update_check": "off"})
    monkeypatch.setattr(updates, "utcnow", lambda: later + timedelta(days=2))
    assert updates.check_if_due() is None
    assert len(github.requests) == 2
    up = admin_client.get("/api/system/update").json()
    assert up == {**up, "enabled": False, "available": False, "latest": None}
    assert admin_client.post("/api/system/update/check").status_code == 400


def test_health_says_ok_and_the_version_only(client, monkeypatch):
    assert client.get("/api/system/health").json() == {"ok": True, "version": __version__}
    monkeypatch.setattr(
        status, "_folder_takes_a_write", lambda: (False, "The data folder can't be written to.")
    )
    r = client.get("/api/system/health")
    assert r.status_code == 503 and r.json() == {"ok": False, "version": __version__}


def test_the_status_page(app, admin_client, github):
    admin_client.post("/api/backups")
    o = admin_client.get("/api/system/overview").json()
    assert o["version"] == __version__ and o["schema"] >= 2
    assert set(o["sizes"]) == {"database", "pictures", "igdb_pictures", "backups"}
    assert o["sizes"]["database"] > 0 and o["sizes"]["backups"] > 0
    assert o["last_backup"]["kind"] == "manual" and o["next_daily_backup"]
    checks = {c["name"]: c for c in o["checks"]}
    for name in ("Database", "Data folder", "Free space", "Backups"):
        assert checks[name]["ok"] is True, checks[name]
    assert o["ok"] is True
    assert [d["source"] for d in o["data"]] == ["reference", "games", "library", "igdb"]

    make_user(admin_client, "kid", must_change_password=False)
    assert sign_in(app, "kid", "first password 1").get("/api/system/overview").status_code == 403
    assert client_for(app).get("/api/system/overview").status_code == 401


def test_status_checks_fail_for_real(admin_client, monkeypatch):
    # A reading that stopped, with its source set up.
    with SessionLocal() as db:
        db.add(
            models.LoadRun(
                source="reference", ok=False, finished_at=models.utcnow(), error="Wikidata timed out"
            )
        )
        db.commit()
    # No backup though the server has run for a day.
    monkeypatch.setattr(status, "STARTED_AT", status.utcnow() - timedelta(days=1))
    monkeypatch.setattr(status, "LOW_SPACE", 10**18)
    o = admin_client.get("/api/system/overview").json()
    checks = {c["name"]: c for c in o["checks"]}
    assert checks["Backups"]["ok"] is False and "no backup" in checks["Backups"]["detail"]
    assert checks["Free space"]["ok"] is False
    reading = checks["Consoles, companies and series (Wikipedia and Wikidata)"]
    assert reading["ok"] is False and "Wikidata timed out" in reading["detail"]
    assert o["ok"] is False


@pytest.mark.parametrize(
    ("hours", "said"), [(30, "more than a day old"), (50, "2 days old"), (24 * 9, "9 days old")]
)
def test_a_late_backup_says_its_age_in_plain_words(admin_client, monkeypatch, hours, said):
    made = (status.utcnow() - timedelta(hours=hours)).isoformat()
    monkeypatch.setattr(status.backups, "problem", lambda: None)
    monkeypatch.setattr(status.backups, "daily_on", lambda: True)
    monkeypatch.setattr(status.backups, "latest", lambda: {"created_at": made})
    checks = {c["name"]: c for c in admin_client.get("/api/system/overview").json()["checks"]}
    assert checks["Backups"] == {"name": "Backups", "ok": False, "detail": f"The newest backup is {said}."}


def test_the_version_is_the_one_in_pyproject_spelled_like_the_tag():
    import tomllib
    from pathlib import Path

    import thevault

    written = tomllib.loads(
        (Path(thevault.__file__).resolve().parents[1] / "pyproject.toml").read_text("utf-8")
    )
    assert __version__ == written["project"]["version"]
    assert thevault.semver("0.10.0b1") == "0.10.0-beta.1"
    assert thevault.semver("1.0.0rc2") == "1.0.0-rc.2"
    assert thevault.semver("1.0.0a3") == "1.0.0-alpha.3"
    assert thevault.semver("1.0.0") == "1.0.0"


def test_an_answer_too_deep_to_read_is_a_problem_not_a_crash(admin_client, github, monkeypatch):
    """Python 3.13 gives up on JSON nested very deep (RecursionError)."""
    read = httpx.Response.json

    def too_deep(self, **kwargs):
        if str(self.request.url) == updates.RELEASES_URL:
            raise RecursionError("maximum recursion depth exceeded")
        return read(self, **kwargs)

    monkeypatch.setattr(httpx.Response, "json", too_deep)
    up = admin_client.post("/api/system/update/check").json()
    assert up["available"] is False and up["problem"] == "GitHub's answer couldn't be read."
