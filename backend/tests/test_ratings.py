"""Each person's own ratings (0 to 100), the Played status, Our house, the
rating controllers, and Rate games you know."""

import re
from pathlib import Path

from thevault import models
from thevault.db import SessionLocal

from .conftest import client_for, make_user, sign_in
from .test_plays import add_games, play


def rate(c, game, rating):
    return c.put(f"/api/consoles/nes/games/{game}/rating", json={"rating": rating})


def test_rating_a_game_marks_it_played_and_clearing_keeps_the_status(admin_client):
    add_games()
    r = rate(admin_client, "zelda", 80)
    assert r.status_code == 200
    assert r.json()["play"] == {"status": "played", "started_on": None, "finished_on": None, "rating": 80}
    # A status the person sets keeps the rating.
    r = play(admin_client, "zelda", status="finished", finished_on="2026-12-20")
    assert r.json()["play"]["rating"] == 80
    # Taking the status away from a rated game leaves it Played, without days.
    r = play(admin_client, "zelda", status=None)
    assert r.json()["play"] == {"status": "played", "started_on": None, "finished_on": None, "rating": 80}
    # No rating is not a zero: the rating goes, the status stays.
    r = rate(admin_client, "zelda", None)
    assert r.json()["play"] == {"status": "played", "started_on": None, "finished_on": None, "rating": None}
    # Now the status can go, and the row with it.
    assert play(admin_client, "zelda", status=None).json()["play"] is None
    with SessionLocal() as db:
        assert db.query(models.Play).count() == 0
    # Taking away a rating that isn't there changes nothing.
    assert rate(admin_client, "zelda", None).json()["play"] is None


def test_a_rating_is_0_to_100_and_zero_is_a_rating(admin_client):
    add_games()
    for bad in (101, -1, 50.5, "a lot"):
        assert rate(admin_client, "tetris", bad).status_code == 422
    assert rate(admin_client, "tetris", 0).json()["play"]["rating"] == 0
    assert rate(admin_client, "tetris", 100).json()["play"]["rating"] == 100
    assert admin_client.put("/api/consoles/nes/games/nope/rating", json={"rating": 5}).status_code == 404
    # Played can be set by itself too.
    assert play(admin_client, "metroid", status="played").json()["play"]["status"] == "played"


def test_ratings_are_private_and_the_rated_list_is_best_first(admin_client, app):
    add_games()
    rate(admin_client, "tetris", 60)
    rate(admin_client, "zelda", 95)
    play(admin_client, "metroid", status="played")
    mine = admin_client.get("/api/me/games", params={"list": "rated"}).json()
    assert [g["slug"] for g in mine["games"]] == ["zelda", "tetris"]
    assert [g["play"]["rating"] for g in mine["games"]] == [95, 60]
    assert mine["rated_count"] == 2
    assert mine["play_counts"] == {"played": 3}
    played = admin_client.get("/api/me/games", params={"list": "played"}).json()
    assert [g["slug"] for g in played["games"]] == ["metroid", "tetris", "zelda"]

    make_user(admin_client, must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/me/games", params={"list": "rated"}).json()["games"] == []
    assert kid.get("/api/consoles/nes/games/zelda").json()["play"] is None


def test_our_house_is_everyone_who_shares_their_ratings(admin_client, app):
    add_games()
    make_user(admin_client, "kid", must_change_password=False)
    make_user(admin_client, "gran", must_change_password=False)
    make_user(admin_client, "away", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    gran = sign_in(app, "gran", "first password 1")
    away = sign_in(app, "away", "first password 1")

    rate(admin_client, "zelda", 80)
    rate(kid, "zelda", 61)
    rate(gran, "zelda", 10)
    rate(away, "zelda", 100)
    # Nobody shares yet.
    assert admin_client.get("/api/consoles/nes/games/zelda").json()["house"] is None

    assert admin_client.put("/api/me/share-ratings", json={"on": True}).json() == {"share_ratings": True}
    kid.put("/api/me/share-ratings", json={"on": True})
    away.put("/api/me/share-ratings", json={"on": True})
    # A profile that's turned off doesn't count.
    away_id = next(u["id"] for u in admin_client.get("/api/users").json() if u["username"] == "away")
    assert admin_client.patch(f"/api/users/{away_id}", json={"is_active": False}).status_code == 200
    # Gran doesn't share, but sees the house.
    page = gran.get("/api/consoles/nes/games/zelda").json()
    assert page["house"] == {"rating": 70, "people": 2}
    assert page["play"]["rating"] == 10
    assert gran.get("/api/consoles/nes/games/tetris").json()["house"] is None

    assert admin_client.get("/api/auth/status").json()["user"]["share_ratings"] is True
    kid.put("/api/me/share-ratings", json={"on": False})
    assert gran.get("/api/consoles/nes/games/zelda").json()["house"] == {"rating": 80, "people": 1}


def test_the_rating_controller_is_each_persons_own(admin_client, app):
    assert admin_client.get("/api/auth/status").json()["user"]["controller_style"] is None
    r = admin_client.put("/api/me/controller-style", json={"style": "three"})
    assert r.json() == {"controller_style": "three"}
    assert admin_client.get("/api/auth/status").json()["user"]["controller_style"] == "three"
    assert admin_client.put("/api/me/controller-style", json={"style": "joystick 9000"}).status_code == 422
    # Back to matching each console.
    assert admin_client.put("/api/me/controller-style", json={"style": None}).json() == {
        "controller_style": None
    }
    assert client_for(app).put("/api/me/controller-style", json={"style": "flat"}).status_code == 401
    # The newest drawing, the pad with offset sticks.
    assert admin_client.put("/api/me/controller-style", json={"style": "offset"}).json() == {
        "controller_style": "offset"
    }


def test_the_server_knows_every_drawing_the_website_has():
    """models.CONTROLLER_STYLES is what the website draws, in the same order."""
    shapes = Path(__file__).resolve().parents[2] / "frontend" / "src" / "controllerShapes.js"
    text = shapes.read_text(encoding="utf-8")
    block = text[text.index("export const SHAPES = {") : text.index("export const STYLE_IDS")]
    assert tuple(re.findall(r"^  (\w+): \{$", block, re.M)) == models.CONTROLLER_STYLES
    assert len(models.CONTROLLER_STYLES) == 10


def add_known() -> None:
    """Scores and versions that say how well known each NES game is."""
    add_games()
    with SessionLocal() as db:
        games = {g.slug: g for g in db.query(models.Game)}
        igdb = models.IgdbGame(id=1, name="x")
        db.add(igdb)
        db.flush()
        for slug, users, critics in (("tetris", 500, 20), ("zelda", 300, 10)):
            g = games[slug]
            db.add(
                models.GameFacts(
                    game_id=g.id,
                    console_id=g.console_id,
                    igdb_id=igdb.id,
                    user_count=users,
                    critic_count=critics,
                )
            )
        db.commit()


def test_rate_games_you_know_brings_well_known_games_once(admin_client):
    add_known()
    # Nothing marked or played yet: no consoles to start from.
    assert admin_client.get("/api/rate/known").json()["games"] == []
    known = admin_client.get("/api/rate/known", params={"consoles": "nes,nope,nes"}).json()
    assert [c["slug"] for c in known["consoles"]] == ["nes"]
    assert [g["slug"] for g in known["games"]] == ["tetris", "zelda", "metroid"]

    # A game with a play status comes first; with no console asked for, the
    # consoles they have games on are used.
    play(admin_client, "metroid", status="finished")
    known = admin_client.get("/api/rate/known").json()
    assert [c["slug"] for c in known["consoles"]] == ["nes"]
    assert [g["slug"] for g in known["games"]] == ["metroid", "tetris", "zelda"]
    assert known["games"][0]["play"]["status"] == "finished"

    # Rated and skipped games don't come again; Not for me isn't a skip.
    rate(admin_client, "metroid", 70)
    skip = admin_client.put("/api/consoles/nes/games/tetris/hide", json={"kind": "skip"})
    assert skip.status_code == 204
    admin_client.put("/api/consoles/nes/games/zelda/hide", json={"kind": "not_for_me"})
    known = admin_client.get("/api/rate/known").json()
    assert [g["slug"] for g in known["games"]] == ["zelda"]
    assert known["skipped"] == 1
    # Twice is the same as once; un-skipping one brings it back.
    admin_client.put("/api/consoles/nes/games/tetris/hide", json={"kind": "skip"})
    admin_client.put("/api/consoles/nes/games/tetris/hide", json={"kind": "skip", "on": False})
    assert [g["slug"] for g in admin_client.get("/api/rate/known").json()["games"]] == ["tetris", "zelda"]
    admin_client.put("/api/consoles/nes/games/tetris/hide", json={"kind": "skip"})
    assert admin_client.delete("/api/rate/skipped").json() == {"brought_back": 1}
    assert admin_client.get("/api/rate/known").json()["skipped"] == 0
    assert admin_client.put("/api/consoles/nes/games/zelda/hide", json={"kind": "later"}).status_code == 422
    with SessionLocal() as db:
        assert [h.kind for h in db.query(models.GameHide)] == ["not_for_me"]


def test_my_export_has_ratings_settings_and_games_set_aside(admin_client):
    add_games()
    rate(admin_client, "zelda", 88)
    admin_client.put("/api/consoles/nes/games/tetris/hide", json={"kind": "skip"})
    admin_client.put("/api/me/controller-style", json={"style": "flat"})
    data = admin_client.get("/api/me/export").json()
    assert data["plays"][0]["rating"] == 88
    assert data["profile"]["rating_controller"] == "flat"
    assert data["profile"]["ratings_shared_with_everyone_here"] is False
    assert [(h["game"], h["why"]) for h in data["games_set_aside"]] == [("Tetris", "skip")]
