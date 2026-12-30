from unittest.mock import ANY

import pytest

from thevault.config import settings
from thevault.services import games

from . import fake_lists as fl
from .conftest import client_for


@pytest.fixture
def library(admin_client, wiki, tmp_path, monkeypatch):
    """Stand-in Wikidata facts plus the made-up game lists."""
    r = admin_client.post("/api/data/reference/refresh")
    assert r.status_code == 202 and r.json()["run"]["ok"] is True
    monkeypatch.setattr(settings, "lists_dir", fl.write_all(tmp_path / "lists"))
    games.run()
    return admin_client


def find(client, q):
    r = client.get("/api/search", params={"q": q})
    assert r.status_code == 200, r.text
    return r.json()


def titles(body):
    return [(g["title"], g["console"]["short_name"]) for g in body["games"]]


def test_games_by_title_in_any_region(library):
    body = find(library, "mario")
    assert titles(body) == [("Super Mario Bros.", "NES")]
    assert body["games"][0] == {
        "slug": "super-mario-bros",
        "title": "Super Mario Bros.",
        "variant": None,
        "console": {"slug": "nes", "name": "Nintendo Entertainment System", "short_name": "NES"},
        "regions": ["na", "eu", "jp"],
        "id": ANY,
        "mark": None,
        "form": None,
        "server": None,
        "owned": False,
        "wanted": False,
        "request": None,
        "play": None,
    }
    assert [s["slug"] for s in body["series"]] == ["super-mario"]
    assert titles(find(library, "rockman")) == [("Mega Man", "NES")]
    assert titles(find(library, "zelda legend")) == [("The Legend of Zelda", "NES")]
    assert titles(find(library, "The Legend of Zelda")) == [("The Legend of Zelda", "NES")]
    # Unlicensed games stay out, as on the console pages.
    body = find(library, "tetris")
    assert titles(body) == [("Tetris", "GB")] and body["games_total"] == 1


def test_closest_titles_come_first(library):
    fl.nointro(
        settings.lists_dir,
        fl.NES,
        "20250101-000000",
        [
            ("0001", None, "Mega Man 2 (USA)", None),
            ("0002", None, "Mega Man (USA)", None),
            ("0003", None, "Rockin' Kats - Mega Mania (USA)", None),
        ],
    )
    games.run()
    assert [t for t, _ in titles(find(library, "mega man"))] == [
        "Mega Man",
        "Mega Man 2",
        "Rockin' Kats - Mega Mania",
    ]
    assert titles(find(library, "egaman")) == []
    assert [t for t, _ in titles(find(library, "mega"))] == [
        "Mega Man",
        "Mega Man 2",
        "Rockin' Kats - Mega Mania",
    ]


def test_consoles_companies_and_series(library):
    # Other names count: the Famicom is the NES, the Super Famicom the SNES.
    assert [c["slug"] for c in find(library, "famicom")["consoles"]] == ["nes", "famicom_fds", "snes"]
    assert find(library, "nes")["consoles"][0]["slug"] == "nes"
    body = find(library, "nintendo")
    assert [c["slug"] for c in body["companies"]] == ["nintendo"]
    assert "gb" in [c["slug"] for c in body["consoles"]]
    body = find(library, "final fantasy")
    assert [s["name"] for s in body["series"]] == ["Final Fantasy"]
    assert titles(body) == [("Final Fantasy VII", "PS1")]


def test_short_or_odd_searches(library):
    assert find(library, "a") == {
        "q": "a",
        "consoles": [],
        "companies": [],
        "series": [],
        "games": [],
        "games_total": 0,
    }
    assert find(library, "100%_")["games"] == []
    assert library.get("/api/search", params={"q": "x" * 101}).status_code == 422
    assert library.get("/api/search").status_code == 422


def test_a_series_page(library):
    r = library.get("/api/series/super-mario")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Super Mario" and body["started"] == "1985"
    assert body["developer"] == {"slug": "nintendo", "name": "Nintendo"}
    assert body["publisher"] == {"slug": "nintendo", "name": "Nintendo"}
    assert body["wikipedia_url"] == "https://en.wikipedia.org/wiki/Super_Mario"
    assert body["match"] == "super mario"
    assert body["games_total"] == body["games_shown"] == 1
    assert body["consoles"] == [
        {
            "console": {"slug": "nes", "name": "Nintendo Entertainment System", "short_name": "NES"},
            "games": [
                {
                    "slug": "super-mario-bros",
                    "title": "Super Mario Bros.",
                    "variant": None,
                    "regions": ["na", "eu", "jp"],
                    "id": ANY,
                    "mark": None,
                    "form": None,
                    "server": None,
                    "owned": False,
                    "wanted": False,
                    "request": None,
                    "play": None,
                }
            ],
        }
    ]
    ff = library.get("/api/series/final-fantasy").json()
    assert ff["developer"]["name"] == "Square"
    assert [g["console"]["slug"] for g in ff["consoles"]] == ["ps1"]
    assert library.get("/api/series/nothing").status_code == 404


def test_search_and_series_say_what_you_own(library):
    r = library.put("/api/consoles/nes/games/super-mario-bros/mark", json={"mark": "own"})
    assert r.status_code == 200, r.text
    found = find(library, "mario")["games"][0]
    assert found["owned"] is True and found["mark"] == "own"
    series = library.get("/api/series/super-mario").json()["consoles"][0]["games"][0]
    assert series["owned"] is True and series["wanted"] is False


def test_search_needs_sign_in(app, library):
    with client_for(app) as anon:
        assert anon.get("/api/search", params={"q": "mario"}).status_code == 401
        assert anon.get("/api/series/super-mario").status_code == 401
