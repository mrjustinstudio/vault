"""The Sources and credits page."""

from .conftest import client_for
from .test_catalog import shelves  # noqa: F401  (fixture)


def test_empty_before_anything_is_read(admin_client):
    r = admin_client.get("/api/credits")
    assert r.status_code == 200
    assert r.json() == {
        "counts": {"games": 0, "igdb_games": 0, "wikidata_consoles": 0, "wikipedia_intros": 0, "photos": 0},
        "photos": [],
    }


def test_every_photo_shown_has_its_credit(shelves):  # noqa: F811
    data = shelves.get("/api/credits").json()
    assert data["counts"]["wikidata_consoles"] >= 5 and data["counts"]["wikipedia_intros"] >= 2
    # One picture used twice (a logo two companies share) counts once.
    assert data["counts"]["photos"] == len({p["page_url"] for p in data["photos"]}) >= 1
    nes = next(p for p in data["photos"] if p["link"] == "/consoles/nes")
    assert nes["name"] == "Nintendo Entertainment System" and nes["what"] == "Photo"
    assert nes["artist"] == "Evan-Amos" and nes["license"] == "Public domain"
    assert nes["page_url"].startswith("https://commons.wikimedia.org/")
    # Only pictures pages actually show: every console with a photo is here.
    consoles = shelves.get("/api/consoles").json()["consoles"]
    with_photo = {f"/consoles/{c['slug']}" for c in consoles if c["picture"]}
    assert with_photo == {p["link"] for p in data["photos"] if p["what"] == "Photo"}


def test_needs_sign_in(app, admin_client):
    with client_for(app) as visitor:
        assert visitor.get("/api/credits").status_code == 401
