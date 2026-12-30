import json
from collections import Counter

import httpx
import pytest
from sqlalchemy import select

from thevault.config import settings
from thevault.services import games, requesting
from thevault.sources import http as net

from . import fake_lists as fl
from .conftest import make_user, sign_in

KEY = "test-requestarr-service-key"
URL = "http://requestarr.test:7979"
ZELDA = "/api/consoles/nes/games/the-legend-of-zelda"


class FakeRequestarr:
    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.bodies: list[dict] = []
        self.users: list[str | None] = []
        # Requestarr's profiles, by name in lower case, with its own spelling.
        self.profiles = {"kid": "kid", "boss": "Boss", "big kid": "Big Kid"}
        # Each profile's user_ref; a profile made again gets a new one.
        self.refs = {"kid": "refkid0000000001", "boss": "refboss000000001", "big kid": "refbigkid0000001"}
        # Profiles that haven't signed in to Requestarr yet.
        self.not_signed_in: set[str] = set()
        self.requests: dict[int, dict] = {}
        self.limit: str | None = None
        self.down = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        path, method = request.url.path, request.method
        self.calls[f"{method} {path}"] += 1
        if request.headers.get("x-api-key") != KEY:
            return httpx.Response(401, json={"detail": "Not authenticated"})
        who = request.headers.get("x-requestarr-user")
        if path == "/api/service/ping":
            # "user" only when one was named and found.
            found = self.profiles.get((who or "").lower())
            ref = self.refs.get((who or "").lower()) if found else None
            return httpx.Response(
                200, json={"ok": True, "version": "0.9.0", "app": "The Vault", "user": found, "user_ref": ref}
            )
        self.users.append(who)
        if (who or "").lower() not in self.profiles:
            return httpx.Response(404, json={"detail": f"No Requestarr profile named {who}."})
        if who.lower() in self.not_signed_in:
            return httpx.Response(
                403,
                json={
                    "detail": f"{who} has to sign in to Requestarr once before other apps can ask for them."
                },
            )
        if path == "/api/service/requests" and method == "POST":
            body = json.loads(request.content)
            self.bodies.append(body)
            for r in self.requests.values():
                if (r["platform"], r["foreign_id"]) == (body["platform"], body["key"]):
                    # All of your own request; only what and where of someone else's.
                    seen = (
                        r | {"mine": True}
                        if r["user"] == who.lower()
                        else {k: r[k] for k in ("kind", "title", "platform", "status")} | {"mine": False}
                    )
                    return httpx.Response(
                        409,
                        json={"detail": f"{r['title']} (NES) has already been requested.", "request": seen},
                    )
            if self.limit:
                return httpx.Response(429, json={"detail": self.limit})
            rid = len(self.requests) + 1
            self.requests[rid] = {
                "id": rid,
                "kind": "game",
                "title": body["title"],
                "provider": "dat",
                "foreign_id": body["key"],
                "platform": body["platform"],
                "status": "pending",
                "user": who.lower(),
                "decline_reason": None,
                "error": None,
            }
            return httpx.Response(201, json=self.requests[rid])
        if path == "/api/service/requests" and method == "GET":
            mine = [r for r in self.requests.values() if r["user"] == who.lower()]
            return httpx.Response(200, json=mine)
        if path.startswith("/api/service/requests/") and method == "DELETE":
            r = self.requests.get(int(path.rsplit("/", 1)[1]))
            if r is None or r["user"] != who.lower():
                return httpx.Response(404, json={"detail": "No such request."})
            if r["status"] != "pending":
                return httpx.Response(409, json={"detail": "Only requests still waiting can be cancelled."})
            del self.requests[r["id"]]
            return httpx.Response(204)
        return httpx.Response(404, json={"detail": "Not found"})


@pytest.fixture
def requestarr(monkeypatch, tmp_path) -> FakeRequestarr:
    fake = FakeRequestarr()
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(fake.handle))
    monkeypatch.setattr(settings, "requestarr_url", URL)
    monkeypatch.setattr(settings, "requestarr_api_key", KEY)
    monkeypatch.setattr(settings, "lists_dir", fl.write_all(tmp_path / "lists"))
    games.run()
    return fake


@pytest.fixture
def kid(app, admin_client):
    made = make_user(admin_client, "kid", must_change_password=False)
    link(admin_client, made["id"], "kid")
    return sign_in(app, "kid", "first password 1")


def link(admin_client, user_id, name):
    r = admin_client.patch(f"/api/users/{user_id}", json={"requestarr_name": name})
    assert r.status_code == 200, r.text
    return r.json()


def my_id(admin_client):
    return admin_client.get("/api/users").json()[0]["id"]


def want(client, path=ZELDA, mark="want"):
    r = client.put(f"{path}/mark", json={"mark": mark})
    assert r.status_code == 200, r.text
    return r.json()


def test_i_want_this_asks_requestarr(kid, requestarr):
    out = want(kid)
    assert out["wanted"] is True
    assert out["request"] == {"status": "pending", "note": None}
    assert requestarr.bodies == [
        {
            "kind": "game",
            "platform": "nes",
            "title": "The Legend of Zelda",
            "key": "legendofzelda",
            "names": ["Legend of Zelda, The (USA)", "Zelda no Densetsu - The Hyrule Fantasy (Japan) (En)"],
        }
    ]
    assert requestarr.users == ["kid"]
    # Ticking it again doesn't ask twice.
    want(kid)
    assert requestarr.calls["POST /api/service/requests"] == 1


def test_the_page_follows_the_request(kid, requestarr):
    want(kid)
    requestarr.requests[1]["status"] = "approved"
    assert kid.get(ZELDA).json()["request"] == {"status": "approved", "note": None}
    requestarr.requests[1].update(status="declined", decline_reason="We have the Japanese one.")
    wants = kid.get("/api/me/games", params={"list": "want"}).json()
    assert wants["games"][0]["request"] == {"status": "declined", "note": "We have the Japanese one."}
    # Approved but couldn't be sent to Arcadarr.
    requestarr.requests[1].update(status="failed", decline_reason=None, error="Arcadarr didn't answer.")
    assert kid.get(ZELDA).json()["request"] == {"status": "failed", "note": "Arcadarr didn't answer."}
    # When Requestarr is away, the last known status stays.
    requestarr.down = True
    assert kid.get(ZELDA).json()["request"]["status"] == "failed"


def test_every_game_list_shows_the_request(kid, requestarr):
    want(kid)
    requestarr.requests[1]["status"] = "approved"
    kid.get(ZELDA)  # brings the status up to date
    found = kid.get("/api/search", params={"q": "zelda"}).json()["games"][0]
    assert found["request"] == {"status": "approved", "note": None} and found["wanted"] is True
    listed = kid.get("/api/consoles/nes/games").json()["games"]
    assert [g["request"]["status"] for g in listed if g["request"]] == ["approved"]
    # My games counts both lists for the buttons.
    mine = kid.get("/api/me/games", params={"list": "own"}).json()
    assert mine["mark_counts"] == {"own": 0, "want": 1}


def test_unticking_takes_back_a_waiting_request(kid, requestarr):
    want(kid)
    assert want(kid, mark=None)["request"] is None
    assert requestarr.requests == {}
    # Switching to "I own this" does too.
    want(kid)
    assert len(requestarr.requests) == 1
    assert want(kid, mark="own")["request"] is None
    assert requestarr.requests == {}
    # An approved request stays in Requestarr.
    want(kid)
    rid = max(requestarr.requests)
    requestarr.requests[rid]["status"] = "approved"
    kid.get(ZELDA)
    want(kid, mark=None)
    assert requestarr.requests[rid]["status"] == "approved"


def test_requestarr_says_no(app, admin_client, kid, requestarr):
    link(admin_client, my_id(admin_client), "boss")
    want(kid)
    # Someone else asked first: Requestarr's words, and that request's status.
    boss = want(admin_client)
    assert boss["wanted"] is True
    assert boss["request"] == {
        "status": "pending",
        "note": "The Legend of Zelda (NES) has already been requested.",
    }
    # Un-ticking doesn't touch someone else's request.
    want(admin_client, mark=None)
    assert requestarr.calls["DELETE /api/service/requests/1"] == 0
    assert requestarr.requests[1]["status"] == "pending"

    requestarr.limit = "You've reached your limit of 5 games a week."
    out = want(kid, path="/api/consoles/nes/games/super-mario-bros")
    assert out["wanted"] is True  # the wishlist mark is kept
    assert out["request"] == {"status": None, "note": "You've reached your limit of 5 games a week."}
    # Untick and tick to try again.
    requestarr.limit = None
    want(kid, path="/api/consoles/nes/games/super-mario-bros", mark=None)
    assert want(kid, path="/api/consoles/nes/games/super-mario-bros")["request"]["status"] == "pending"


def test_nobody_asks_until_linked(app, admin_client, requestarr):
    made = make_user(admin_client, "kiddo", must_change_password=False)
    kiddo = sign_in(app, "kiddo", "first password 1")
    # Not linked: only a wishlist, and Requestarr isn't asked at all.
    assert want(kiddo)["request"] == {"status": None, "note": requesting.NOT_LINKED}
    assert requestarr.calls["POST /api/service/requests"] == 0
    # Linking checks the name with Requestarr and keeps its spelling.
    r = admin_client.patch(f"/api/users/{made['id']}", json={"requestarr_name": "Nobody"})
    assert r.status_code == 422 and r.json()["detail"] == "Requestarr has no profile named Nobody."
    assert link(admin_client, made["id"], "  big   KID ")["requestarr_name"] == "Big Kid"
    want(kiddo, mark=None)
    assert want(kiddo)["request"]["status"] == "pending"
    assert requestarr.users[-1] == "Big Kid"
    # Unlinking stops it again.
    assert link(admin_client, made["id"], "")["requestarr_name"] is None
    requestarr.down = True
    r = admin_client.patch(f"/api/users/{made['id']}", json={"requestarr_name": "kid"})
    assert r.status_code == 502 and r.json()["detail"].endswith("Nothing was changed.")


def test_someone_who_has_not_signed_in_to_requestarr(kid, requestarr):
    requestarr.not_signed_in.add("kid")
    out = want(kid)
    assert out["wanted"] is True
    assert out["request"] == {
        "status": None,
        "note": "kid has to sign in to Requestarr once before other apps can ask for them.",
    }


def test_unreachable_or_wrong_key(kid, requestarr, monkeypatch):
    requestarr.down = True
    assert want(kid)["request"] == {"status": None, "note": requesting.UNREACHABLE}
    requestarr.down = False
    want(kid, mark=None)
    monkeypatch.setattr(settings, "requestarr_api_key", "wrong")
    out = want(kid)
    assert out["request"] == {"status": None, "note": requesting.KEY_REFUSED}
    assert KEY not in json.dumps(out)


def test_without_requestarr_it_is_only_a_wishlist(kid, requestarr, monkeypatch):
    monkeypatch.setattr(settings, "requestarr_url", None)
    out = want(kid)
    assert out["wanted"] is True and out["request"] is None
    assert sum(requestarr.calls.values()) == 0


def test_a_link_back_when_the_address_is_set(kid, requestarr, monkeypatch):
    monkeypatch.setattr(settings, "public_url", "https://vault.example.test/")
    want(kid)
    assert requestarr.bodies[0]["link"] == "https://vault.example.test/consoles/nes/games/the-legend-of-zelda"


def test_settings_can_check_requestarr(admin_client, requestarr, monkeypatch):
    assert admin_client.get("/api/data/status").json()["requestarr_set"] is True
    assert admin_client.post("/api/data/requestarr/check").json() == {
        "ok": True,
        "detail": "Requestarr 0.9.0 answered and took the key. "
        "You aren't linked to a Requestarr profile yet; link yourself on Users.",
    }
    link(admin_client, my_id(admin_client), "boss")
    assert admin_client.post("/api/data/requestarr/check").json()["detail"].endswith("You are Boss there.")
    # The profile was removed in Requestarr since.
    del requestarr.profiles["boss"]
    assert (
        admin_client.post("/api/data/requestarr/check")
        .json()["detail"]
        .endswith("It has no profile named Boss any more; link yourself again on Users.")
    )
    monkeypatch.setattr(settings, "requestarr_api_key", "wrong")
    assert admin_client.post("/api/data/requestarr/check").json() == {
        "ok": False,
        "detail": requesting.KEY_REFUSED,
    }
    monkeypatch.setattr(settings, "requestarr_url", None)
    assert admin_client.post("/api/data/requestarr/check").json() == {
        "ok": False,
        "detail": requesting.NOT_SET,
    }
    assert admin_client.get("/api/data/status").json()["requestarr_set"] is False


def test_an_earlier_request_made_in_requestarr(kid, requestarr):
    # Asked for in Requestarr's own app before ticking it here.
    requestarr.requests[7] = {
        "id": 7,
        "kind": "game",
        "title": "Legend of Zelda, The",
        "provider": "dat",
        "foreign_id": "legendofzelda",
        "platform": "nes",
        "status": "approved",
        "user": "kid",
        "decline_reason": None,
        "error": None,
    }
    assert want(kid)["request"] == {"status": "approved", "note": None}
    requestarr.requests[7]["status"] = "available"
    assert kid.get(ZELDA).json()["request"] == {"status": "available", "note": None}


def test_a_profile_made_again_under_the_same_name(app, admin_client, kid, requestarr):
    assert want(kid)["request"]["status"] == "pending"
    want(kid, mark=None)
    # Requestarr's "kid" was removed and a new "kid" made: same name, new user_ref.
    requestarr.refs["kid"] = "refkid0000000002"
    posts = requestarr.calls["POST /api/service/requests"]
    assert want(kid)["request"] == {"status": None, "note": requesting.RELINK}
    assert requestarr.calls["POST /api/service/requests"] == posts
    # The Settings check says so too, for an admin in the same spot.
    link(admin_client, my_id(admin_client), "boss")
    requestarr.refs["boss"] = "refboss000000002"
    assert (
        admin_client.post("/api/data/requestarr/check")
        .json()["detail"]
        .endswith("Its Boss was removed and made again since you were linked; link yourself again on Users.")
    )
    # Linking kid again pins the new one.
    kid_id = next(u["id"] for u in admin_client.get("/api/users").json() if u["username"] == "kid")
    link(admin_client, kid_id, "kid")
    want(kid, mark=None)
    assert want(kid)["request"]["status"] == "pending"


def test_a_link_made_before_user_ref_is_pinned_on_first_use(kid, requestarr):
    from thevault.db import SessionLocal
    from thevault.models import User

    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.username == "kid"))
        u.requestarr_ref = None
        db.commit()
    assert want(kid)["request"]["status"] == "pending"
    with SessionLocal() as db:
        assert db.scalar(select(User.requestarr_ref).where(User.username == "kid")) == "refkid0000000001"


def _locked_during_calls(requestarr) -> list[bool]:
    """Each Requestarr call tries to take the database's write lock at once:
    True where something else held it."""
    import sqlite3

    seen: list[bool] = []
    handle = requestarr.handle

    def checking(request):
        con = sqlite3.connect(settings.db_path, timeout=0)
        try:
            con.execute("BEGIN IMMEDIATE")
            con.rollback()
            seen.append(False)
        except sqlite3.OperationalError:
            seen.append(True)
        finally:
            con.close()
        return handle(request)

    requestarr.handle = checking
    net.TRANSPORT = httpx.MockTransport(checking)
    return seen


def test_requestarr_is_asked_with_nothing_held(kid, requestarr):
    """A want, and taking it back, wait for Requestarr with no write open,
    so nobody else's change waits for Requestarr (security-and-quality-pass part C)."""
    seen = _locked_during_calls(requestarr)
    assert want(kid)["request"] == {"status": "pending", "note": None}
    want(kid, mark="own")
    assert requestarr.calls["DELETE /api/service/requests/1"] == 1
    assert seen and not any(seen)


def test_a_sync_stops_asking_once_requestarr_cant_be_reached(kid, requestarr):
    from thevault.db import SessionLocal
    from thevault.models import Game

    with SessionLocal() as db:
        ids = list(db.scalars(select(Game.id).order_by(Game.id).limit(3)))
    tries = []

    def down(request):
        tries.append(request.url.path)
        raise httpx.ConnectError("refused", request=request)

    net.TRANSPORT = httpx.MockTransport(down)
    changes = [{"game_id": i, "mark": "want", "at": "2026-12-30T10:00:00Z"} for i in ids]
    r = kid.post("/api/me/marks/sync", json={"changes": changes})
    assert r.status_code == 200 and r.json()["saved"] == 3
    # One try for the first want; the others are only noted.
    assert tries == ["/api/service/ping"]
    marks = {m["game_id"]: m for m in kid.get("/api/me/marks").json()["marks"]}
    assert all(marks[i]["mark"] == "want" for i in ids)


def test_a_take_back_is_sent_even_after_requestarr_was_unreachable(kid, requestarr):
    from thevault.db import SessionLocal
    from thevault.models import Game

    want(kid)  # request 1, waiting
    with SessionLocal() as db:
        zelda = db.scalar(select(Game.id).where(Game.slug == "the-legend-of-zelda"))
        other = db.scalar(select(Game.id).where(Game.id != zelda).order_by(Game.id))
    calls = []
    handle = requestarr.handle

    def first_down(request):
        calls.append(request.method)
        if len(calls) == 1:
            raise httpx.ConnectError("refused", request=request)
        return handle(request)

    net.TRANSPORT = httpx.MockTransport(first_down)
    from datetime import UTC, datetime, timedelta

    soon = datetime.now(UTC) + timedelta(seconds=5)
    changes = [
        {"game_id": other, "mark": "want", "at": soon.isoformat()},
        {"game_id": zelda, "mark": "own", "at": (soon + timedelta(seconds=1)).isoformat()},
    ]
    r = kid.post("/api/me/marks/sync", json={"changes": changes})
    assert r.status_code == 200, r.text
    assert r.json()["lost"] == []
    assert requestarr.calls["DELETE /api/service/requests/1"] == 1
