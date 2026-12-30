"""Do we already own this? (/api/own): the shelf, the server and others' wants,
kept apart."""

from thevault import models
from thevault.db import SessionLocal

from .conftest import client_for, make_user, sign_in
from .test_play import member, on_server
from .test_plays import add_games


def add_versions() -> None:
    with SessionLocal() as db:
        tetris = db.query(models.Game).filter_by(slug="tetris").one()
        for n, (regions, revision) in enumerate((("USA", None), ("USA", "Rev 1"), ("Europe", None))):
            db.add(
                models.GameVersion(
                    game_id=tetris.id,
                    name=f"Tetris ({regions}){' (' + revision + ')' if revision else ''}",
                    title="Tetris",
                    regions=regions,
                    revision=revision,
                    serial=f"NES-EI-{n}",
                    list_name="Nintendo - NES",
                )
            )
        db.commit()


def found(c, q="tetris") -> dict:
    r = c.get("/api/own", params={"q": q})
    assert r.status_code == 200, r.text
    games = r.json()["games"]
    assert len(games) == 1, games
    return games[0]


def mark(c, game, **body):
    r = c.put(f"/api/consoles/nes/games/{game}/mark", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_shelf_and_the_server_are_two_answers(app, admin_client):
    add_games()
    add_versions()
    on_server("tetris")
    c = member(app, admin_client)
    g = found(c)
    # On the server, not on the shelf: a member's profile doesn't count the server.
    assert (g["mark"], g["form"], g["server"], g["owned"]) == (None, None, "owned", False)
    assert g["console"]["short_name"] == "NES" and g["regions"] == ["na"]
    assert g["versions_total"] == 3
    assert [(v["regions"], v["revision"], v["serial"]) for v in g["versions"]] == [
        (["USA"], None, "NES-EI-0"),
        (["USA"], "Rev 1", "NES-EI-1"),
        (["Europe"], None, "NES-EI-2"),
    ]
    mark(c, "tetris", mark="own", form="file")
    assert (found(c)["mark"], found(c)["form"]) == ("own", "file")
    mark(c, "tetris", mark="own", form="shelf")
    assert (found(c)["mark"], found(c)["form"], found(c)["server"]) == ("own", "shelf", "owned")
    # The admin's profile counts the server's games, but nobody said shelf.
    a = found(admin_client)
    assert (a["owned"], a["mark"], a["form"]) == (True, None, None)


def test_an_admin_sees_who_wants_it_and_others_only_that_someone_does(app, admin_client):
    add_games()
    kid = member(app, admin_client)
    make_user(admin_client, "sam", "first password 2", must_change_password=False, display_name="Sam")
    sam = sign_in(app, "sam", "first password 2")
    mark(sam, "zelda", mark="want")
    mark(kid, "zelda", mark="want")
    a = found(admin_client, "zelda")
    assert (a["others_want"], a["wanted_by"]) == (True, ["kid", "Sam"])
    k = found(kid, "zelda")
    # Kid's own want is theirs, not "someone"; Sam's shows without a name.
    assert (k["mark"], k["others_want"], k["wanted_by"]) == ("want", True, None)
    assert "Sam" not in str(kid.get("/api/own", params={"q": "zelda"}).json())
    # Nobody else wants Metroid.
    assert (found(kid, "metroid")["others_want"], found(admin_client, "metroid")["wanted_by"]) == (False, [])


def test_a_switched_off_profile_wants_nothing(app, admin_client):
    add_games()
    kid = member(app, admin_client)
    made = make_user(admin_client, "sam", "first password 2", must_change_password=False)
    mark(sign_in(app, "sam", "first password 2"), "zelda", mark="want")
    assert admin_client.patch(f"/api/users/{made['id']}", json={"is_active": False}).status_code == 200
    assert found(kid, "zelda")["others_want"] is False
    assert found(admin_client, "zelda")["wanted_by"] == []


def test_short_searches_and_sign_in(app, admin_client):
    add_games()
    assert admin_client.get("/api/own", params={"q": " t "}).json() == {
        "q": "t",
        "games": [],
        "games_total": 0,
    }
    assert client_for(app).get("/api/own", params={"q": "tetris"}).status_code == 401
    assert admin_client.get("/api/own", params={"q": "x" * 101}).status_code == 422
