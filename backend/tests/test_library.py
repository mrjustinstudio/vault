from collections import Counter
from datetime import timedelta
from unittest.mock import ANY

import httpx
import pytest

from thevault.config import settings
from thevault.db import SessionLocal
from thevault.models import Game, LoadRun, ServerGame, utcnow
from thevault.services import games, library
from thevault.sources import http as net

from . import fake_lists as fl
from .conftest import client_for, make_user, sign_in

KEY = "test-arcadarr-key"
URL = "http://arcadarr.test:6502"

NES_ITEMS = [
    # Only the Japanese release is on the server; it is the Mega Man game here.
    {"title": "Rockman", "names": ["Rockman (Japan)"], "status": "owned", "game_id": 7},
    {"title": "Mega Man", "names": ["Mega Man (USA)"], "status": "wanted", "game_id": 8},
    # No list names: matched by title, "The" moved like Arcadarr does.
    {"title": "Legend of Zelda, The", "names": [], "status": "wanted", "game_id": 9},
    {
        "title": "Super Mario Bros.",
        "names": ["Super Mario Bros. (World)"],
        "status": "missing",
        "game_id": None,
    },
    {"title": "Gyromite", "names": ["Gyromite (World)"], "status": "owned", "game_id": 10},
]
PS1_ITEMS = [
    {
        "title": "Final Fantasy VII",
        "names": ["Final Fantasy VII (USA) (Disc 1)", "Final Fantasy VII (USA) (Disc 2)"],
        "status": "owned",
        "game_id": 20,
    },
]


class FakeArcadarr:
    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.params: list[str] = []
        self.keys: set[str | None] = set()
        self.items = {"nes": list(NES_ITEMS), "ps1": list(PS1_ITEMS)}
        self.platforms = [
            {"slug": "nes", "game_count": 5},
            {"slug": "ps1", "game_count": 1},
            {"slug": "gb", "game_count": 0},
            {"slug": "c64", "game_count": 9},
        ]
        self.down = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        assert request.method == "GET", "The Vault must only read from Arcadarr"
        self.calls[request.url.path] += 1
        self.keys.add(request.headers.get("x-api-key"))
        if request.headers.get("x-api-key") != KEY:
            return httpx.Response(401, json={"detail": "Not authenticated"})
        path = request.url.path
        if path == "/api/platforms":
            return httpx.Response(200, json=self.platforms)
        if path.endswith("/completeness"):
            self.params.append(str(request.url.params))
            slug = path.split("/")[3]
            return httpx.Response(200, json={"platform": slug, "items": self.items.get(slug, [])})
        return httpx.Response(404, json={"detail": "Not found"})


@pytest.fixture
def arcadarr(monkeypatch, tmp_path) -> FakeArcadarr:
    fake = FakeArcadarr()
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(fake.handle))
    monkeypatch.setattr(settings, "arcadarr_url", URL + "/")
    monkeypatch.setattr(settings, "arcadarr_api_key", KEY)
    monkeypatch.setattr(settings, "lists_dir", fl.write_all(tmp_path / "lists"))
    games.run()
    return fake


def server_rows() -> dict[str, str]:
    with SessionLocal() as db:
        return {db.get(Game, r.game_id).slug: r.status for r in db.query(ServerGame).all()}


def row(body, slug):
    return next(g for g in body["games"] if g["slug"] == slug)


def test_reads_the_server_library(admin_client, arcadarr):
    r = admin_client.post("/api/data/library/refresh")
    assert r.status_code == 202
    run = r.json()["run"]
    assert run["ok"] is True, run
    assert run["counts"] == {"consoles": 2, "owned": 2, "wanted": 1, "unmatched": 1}
    assert run["problems"] == [
        "Nintendo Entertainment System: 1 title in Arcadarr matched no game here: Gyromite"
    ]
    assert server_rows() == {
        "mega-man": "owned",
        "the-legend-of-zelda": "wanted",
        "final-fantasy-vii": "owned",
    }
    # One look at the systems, one per console both have; never the empty or unknown ones.
    assert arcadarr.calls == Counter(
        {"/api/platforms": 1, "/api/platforms/nes/completeness": 1, "/api/platforms/ps1/completeness": 1}
    )
    assert arcadarr.params == ["include=unlicensed", "include=unlicensed"]
    assert arcadarr.keys == {KEY}

    status = admin_client.get("/api/data/status").json()
    assert status["library"]["arcadarr_set"] is True
    assert status["library"]["last_ok"]["counts"]["owned"] == 2
    assert status["totals"]["on_server"] == 2


def test_a_new_reading_replaces_the_last(admin_client, arcadarr):
    library.run()
    arcadarr.items["nes"] = [
        {"title": "1942", "names": ["1942 (Japan, USA) (En)"], "status": "owned", "game_id": 30}
    ]
    arcadarr.platforms[1]["game_count"] = 0  # the PlayStation games were removed
    library.run()
    assert server_rows() == {"1942": "owned"}


def test_owned_counts_for_the_admin_and_shows_on_the_server_for_others(app, admin_client, arcadarr):
    library.run()
    body = admin_client.get("/api/consoles/nes/games").json()
    assert row(body, "mega-man") == {
        **row(body, "mega-man"),
        "mark": None,
        "server": "owned",
        "owned": True,
        "wanted": False,
    }
    assert row(body, "the-legend-of-zelda")["server"] == "wanted"
    assert row(body, "the-legend-of-zelda")["owned"] is False
    assert body["mine"] == {"all": 1, "na": 1, "eu": 1, "jp": 1}
    page = admin_client.get("/api/consoles/nes/games/mega-man").json()
    assert page["owned"] is True and page["server"] == "owned" and page["server_games_mine"] is True

    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    body = kid.get("/api/consoles/nes/games").json()
    assert row(body, "mega-man")["server"] == "owned"
    assert row(body, "mega-man")["owned"] is False
    assert body["mine"]["all"] == 0
    assert kid.get("/api/auth/status").json()["user"]["server_games_mine"] is False

    # The kid can count the server's games as theirs, and the admin can stop.
    assert kid.put("/api/me/server-games", json={"mine": True}).json()["server_games_mine"] is True
    assert row(kid.get("/api/consoles/nes/games").json(), "mega-man")["owned"] is True
    admin_client.put("/api/me/server-games", json={"mine": False})
    assert row(admin_client.get("/api/consoles/nes/games").json(), "mega-man")["owned"] is False


def test_own_and_want_marks(app, admin_client, arcadarr):
    library.run()
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")

    r = kid.put("/api/consoles/nes/games/super-mario-bros/mark", json={"mark": "own"})
    assert r.status_code == 200
    assert r.json() == {
        "id": ANY,
        "mark": "own",
        "form": None,
        "server": None,
        "owned": True,
        "wanted": False,
        "request": None,
        "play": None,
    }
    assert kid.put("/api/consoles/nes/games/the-legend-of-zelda/mark", json={"mark": "want"}).json() == {
        "id": ANY,
        "mark": "want",
        "form": None,
        "server": "wanted",
        "owned": False,
        "wanted": True,
        "request": None,
        "play": None,
    }
    assert kid.put("/api/consoles/ps1/games/final-fantasy-vii/mark", json={"mark": "own"}).status_code == 200

    def slugs(client, **params):
        return [g["slug"] for g in client.get("/api/consoles/nes/games", params=params).json()["games"]]

    assert slugs(kid, show="mine") == ["super-mario-bros"]
    assert slugs(kid, show="wanted") == ["the-legend-of-zelda"]
    assert slugs(kid, show="missing") == ["1942", "the-legend-of-zelda", "mega-man"]
    # Marks are private: the admin's lists don't change.
    assert slugs(admin_client, show="mine") == ["mega-man"]

    mine = kid.get("/api/me/games", params={"list": "own"}).json()
    assert mine["total"] == 2
    assert [(c["slug"], c["count"]) for c in mine["consoles"]] == [("nes", 1), ("ps1", 1)]
    assert [g["slug"] for g in mine["games"]] == ["super-mario-bros", "final-fantasy-vii"]
    assert mine["games"][0]["console"] == {
        "slug": "nes",
        "name": "Nintendo Entertainment System",
        "short_name": "NES",
    }
    only_ps1 = kid.get("/api/me/games", params={"list": "own", "console": "ps1"}).json()
    assert [g["slug"] for g in only_ps1["games"]] == ["final-fantasy-vii"] and only_ps1["total"] == 1
    wants = kid.get("/api/me/games", params={"list": "want"}).json()
    assert [g["slug"] for g in wants["games"]] == ["the-legend-of-zelda"]

    # Changing and clearing a mark.
    assert (
        kid.put("/api/consoles/nes/games/the-legend-of-zelda/mark", json={"mark": "own"}).json()["owned"]
        is True
    )
    assert (
        kid.put("/api/consoles/nes/games/the-legend-of-zelda/mark", json={"mark": None}).json()["mark"]
        is None
    )
    assert kid.get("/api/me/games", params={"list": "want"}).json()["total"] == 0
    assert kid.put("/api/consoles/nes/games/nothing/mark", json={"mark": "own"}).status_code == 404
    assert kid.put("/api/consoles/nes/games/mega-man/mark", json={"mark": "maybe"}).status_code == 422


def test_marks_need_sign_in(app, admin_client, arcadarr):
    with client_for(app) as anon:
        assert anon.put("/api/consoles/nes/games/mega-man/mark", json={"mark": "own"}).status_code == 401
        assert anon.get("/api/me/games").status_code == 401
        assert anon.put("/api/me/server-games", json={"mine": True}).status_code == 401


def test_not_set_up(admin_client, monkeypatch):
    monkeypatch.setattr(settings, "arcadarr_url", None)
    r = admin_client.post("/api/data/library/refresh")
    assert r.status_code == 409 and r.json()["detail"] == library.NOT_SET
    assert admin_client.get("/api/data/status").json()["library"]["arcadarr_set"] is False
    assert library.due() is False


def test_a_wrong_key_or_no_answer(admin_client, arcadarr, monkeypatch):
    monkeypatch.setattr(settings, "arcadarr_api_key", "wrong")
    with SessionLocal() as db:
        run = db.get(LoadRun, library.run())
        assert run.ok is False
        assert run.error == library.KEY_REFUSED
    monkeypatch.setattr(settings, "arcadarr_api_key", KEY)
    arcadarr.down = True
    with SessionLocal() as db:
        run = db.get(LoadRun, library.run())
        assert run.ok is False
        assert run.error == "arcadarr.test couldn't be reached (ConnectError) (tried 4 times)"
        assert KEY not in (run.error or "") + (run.problems or "")


def test_read_every_hour(arcadarr):
    assert library.due() is True
    library.run()
    assert library.due() is False
    with SessionLocal() as db:
        last = db.query(LoadRun).order_by(LoadRun.id.desc()).first()
        last.started_at = utcnow() - timedelta(hours=2)
        db.commit()
    assert library.due() is True


def test_one_title_naming_two_games_lands_on_the_main_one():
    main = Game(id=1, title="Tetris", variant=None, listed=True)
    other = Game(id=2, title="Tetris", variant="Unl", listed=True)
    assert library.pick([other, main]) is main
    assert library.version_key("Final Fantasy VII (USA) (Disc 2)") == "final fantasy vii (usa)"
    assert library.title_key("Legend of Zelda, The") == library.title_key("The Legend of Zelda")


def test_odd_items_from_arcadarr_are_left_out(admin_client, arcadarr):
    """Anything in Arcadarr's answer that isn't a game it knows is skipped,
    and the reading goes on."""
    arcadarr.items["nes"] = [
        ["not", "a", "game"],
        "Mega Man",
        {"title": ["Mega Man"], "names": "Mega Man (USA)", "status": ["owned"]},
        {"title": None, "names": [None, 7, "Rockman (Japan)"], "status": "owned", "game_id": "7"},
    ]
    arcadarr.platforms += [["odd"], {"slug": ["nes"], "game_count": 3}]
    run = admin_client.post("/api/data/library/refresh").json()["run"]
    assert run["ok"] is True, run
    assert server_rows() == {"mega-man": "owned", "final-fantasy-vii": "owned"}
    with SessionLocal() as db:
        mega = db.query(Game.id).filter(Game.slug == "mega-man").scalar()
        assert db.get(ServerGame, mega).arcadarr_id is None  # "7" isn't an id


def test_an_answer_too_deep_to_read_is_not_json(arcadarr, monkeypatch):
    """Python 3.13 gives up on JSON nested very deep (RecursionError): that's
    an answer that isn't JSON, not a crash."""

    def too_deep(self, **kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(httpx.Response, "json", too_deep)
    with SessionLocal() as db:
        run = db.get(LoadRun, library.run())
        assert run.ok is False
        assert run.error == "arcadarr.test sent something that isn't JSON"
