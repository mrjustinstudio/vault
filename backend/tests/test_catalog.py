from datetime import date

import pytest

from thevault.api import catalog
from thevault.catalog import launch_days
from thevault.catalog.consoles import CONSOLES

from .conftest import client_for, make_user, sign_in

NOW = date.today().year


@pytest.fixture(autouse=True)
def only_wikidata(monkeypatch):
    """These tests are about what the stand-in Wikidata gives; the built-in
    launch-day table has its own tests (test_launch_days.py)."""
    monkeypatch.setattr(launch_days, "_table", lambda: ((), ()))


@pytest.fixture
def shelves(admin_client, wiki):
    """The stand-in Wikidata load: NES, SNES, Game Boy, PlayStation and PS5
    have facts; the other consoles only have what the catalog gives."""
    r = admin_client.post("/api/data/reference/refresh")
    assert r.status_code == 202 and r.json()["run"]["ok"] is True
    return admin_client


def by_slug(rows):
    return {r["slug"]: r for r in rows}


def test_every_console_for_the_timeline(shelves):
    data = shelves.get("/api/consoles").json()
    assert len(data["consoles"]) == len(CONSOLES)
    assert data["first_year"] == 1983 and data["last_year"] == NOW
    rows = by_slug(data["consoles"])
    nes = rows["nes"]
    assert (nes["start"], nes["end"], nes["end_status"]) == (1983, 2003, "ended")
    assert nes["kind"] == "home" and nes["generation"] == 3 and nes["maker"] == "Nintendo"
    assert nes["picture"].startswith("/api/pictures/")
    # No end date: the bar runs to the next console's launch, or a few years, as a guess.
    assert (rows["gb"]["end"], rows["gb"]["end_status"]) == (1989 + catalog.GUESS_YEARS, "unknown")
    assert (rows["ps5"]["start"], rows["ps5"]["end"], rows["ps5"]["end_status"]) == (2020, NOW, "on_sale")
    assert rows["md"]["start"] is None and rows["md"]["end_status"] is None
    # Grouped by generation, then by launch.
    gens = [r["generation"] for r in data["consoles"]]
    assert gens == sorted(gens)
    third = [r["slug"] for r in data["consoles"] if r["generation"] == 3]
    assert third[0] == "nes"


def test_a_bar_runs_to_the_successor_when_the_end_is_unknown():
    class C:
        def __init__(self, slug, released, gen=4, after=None, qid=None, ended=None):
            self.slug, self.released, self.generation = slug, released, gen
            self.followed_by_qid, self.wikidata_id, self.discontinued = after, qid, ended

    out = catalog.spans([C("a", "1990-11-21", after="Q2", qid="Q1"), C("b", "1996-06", gen=5, qid="Q2")])
    assert (out["a"].start, out["a"].end, out["a"].end_status) == (1990, 1996, "unknown")
    out = catalog.spans([C("x", "1999", ended="1998")])
    assert (out["x"].start, out["x"].end) == (1999, 1999)  # a bad end date never runs backwards


def test_a_console_page(shelves):
    nes = shelves.get("/api/consoles/nes").json()
    assert nes["name"] == "Nintendo Entertainment System" and nes["media"] == "Cartridge"
    assert nes["maker"] == {"name": "Nintendo", "slug": "nintendo"}
    assert nes["releases"] == [
        {"region": "na", "name": "North America", "date": "1985-10-18"},
        {"region": "eu", "name": "Europe", "date": "1986-09"},
        {"region": "jp", "name": "Japan", "date": "1983-07-15"},
    ]
    assert nes["released"] == "1983-07-15" and nes["discontinued"] == "2003-09-25"
    assert nes["end_status"] == "ended" and nes["units_sold"] == 61_910_000
    assert nes["intro"].startswith("The Nintendo Entertainment System")
    assert nes["wikipedia_url"] == "https://en.wikipedia.org/wiki/Nintendo_Entertainment_System"
    assert nes["picture"]["artist"] == "Evan-Amos" and nes["picture"]["license"] == "Public domain"
    assert nes["before"] is None
    assert nes["after"] == {
        "slug": "snes",
        "name": "Super Nintendo Entertainment System",
        "short_name": "SNES",
    }
    family = [c["slug"] for c in nes["same_maker"]]
    assert family[:2] == ["gb", "snes"] and "nes" not in family

    snes = shelves.get("/api/consoles/snes").json()
    assert snes["before"]["slug"] == "nes" and snes["picture"] is None
    ps1 = shelves.get("/api/consoles/ps1").json()
    assert ps1["wikipedia_url"] == "https://en.wikipedia.org/wiki/PlayStation_(console)"
    assert ps1["maker"] == {
        "name": "Sony Interactive Entertainment",
        "slug": "sony-interactive-entertainment",
    }
    md = shelves.get("/api/consoles/md").json()
    assert md["releases"] == [] and md["maker"] == {"name": "Sega", "slug": None}
    assert shelves.get("/api/consoles/toaster").status_code == 404


def test_launch_dates_follow_the_region_shown_first(shelves):
    shelves.put("/api/settings", json={"first_region": "jp"})
    regions = [r["region"] for r in shelves.get("/api/consoles/nes").json()["releases"]]
    assert regions == ["jp", "na", "eu"]


def test_a_year_page(shelves):
    y1983 = shelves.get("/api/years/1983").json()
    assert [c["slug"] for c in y1983["launched"]] == ["nes"]
    assert y1983["first_year"] == 1983 and y1983["last_year"] == NOW

    y1985 = shelves.get("/api/years/1985").json()
    assert y1985["launched"] == []
    assert y1985["arrived"] == [
        {
            "console": {"slug": "nes", "name": "Nintendo Entertainment System", "short_name": "NES"},
            "region": "na",
            "name": "North America",
            "date": "1985-10-18",
        }
    ]
    assert [c["slug"] for c in y1985["on_sale"]] == ["nes"]

    y2003 = shelves.get("/api/years/2003").json()
    # The NES's date is Wikidata's; the Super Nintendo's comes from the built-in table.
    assert [c["slug"] for c in y2003["ended"]] == ["nes", "snes"]
    assert y2003["on_sale"] == []  # guessed ends are never listed as on sale

    assert [c["slug"] for c in shelves.get(f"/api/years/{NOW}").json()["on_sale"]] == ["ps5"]
    assert shelves.get("/api/years/1949").status_code == 404
    assert shelves.get(f"/api/years/{NOW + 2}").status_code == 404


def test_a_company_page(shelves):
    nintendo = shelves.get("/api/companies/nintendo").json()
    assert nintendo["name"] == "Nintendo" and nintendo["country"] == "Japan"
    assert nintendo["founded"] == "1889-09-23"
    assert nintendo["wikipedia_url"] == "https://en.wikipedia.org/wiki/Nintendo"
    assert nintendo["logo"]["license"] == "PD-textlogo"
    assert [c["slug"] for c in nintendo["consoles"]] == ["nes", "gb", "snes"]
    assert nintendo["series"] == [
        {
            "slug": "super-mario",
            "name": "Super Mario",
            "started": "1985",
            "role": "Made and published",
            "wikipedia_url": "https://en.wikipedia.org/wiki/Super_Mario",
        }
    ]
    square = shelves.get("/api/companies/square").json()
    assert square["consoles"] == [] and square["logo"] is None and square["wikipedia_url"] is None
    assert [(s["name"], s["role"]) for s in square["series"]] == [("Final Fantasy", "Made")]
    assert shelves.get("/api/companies/nobody").status_code == 404


def test_pages_are_for_signed_in_people(app, shelves):
    stranger = client_for(app)
    for path in ("/api/consoles", "/api/consoles/nes", "/api/years/1985", "/api/companies/nintendo"):
        assert stranger.get(path).status_code == 401, path
    make_user(shelves, "kid", "first password 1", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/consoles/nes").status_code == 200


def test_empty_shelves(admin_client):
    data = admin_client.get("/api/consoles").json()
    assert data["consoles"] == [] and data["first_year"] is None
    assert admin_client.get("/api/years/1990").json()["launched"] == []
