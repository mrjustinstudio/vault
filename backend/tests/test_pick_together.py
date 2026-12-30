"""Picking together on What should we play? (api/play.py `with`, /api/play/people).

Nobody's games or finished list are used until they turn on "Others here can
pick games with you" themselves; the server checks it on every request, and
anyone who hasn't is answered as if no such person existed, admins too."""

from thevault import models
from thevault.db import SessionLocal

from .conftest import make_user, sign_in
from .test_play import member, setup_games, titles
from .test_plays import play

NO_SUCH = "No such person to pick with."


def sam(app, admin_client, *, on=True):
    made = make_user(admin_client, "sam", "first password 2", must_change_password=False)
    c = sign_in(app, "sam", "first password 2")
    if on:
        assert c.put("/api/me/pick-together", json={"on": True}).json() == {"pick_together": True}
    return made["id"], c


def test_off_until_the_person_turns_it_on(app, admin_client):
    sam_id, sam_c = sam(app, admin_client, on=False)
    assert sam_c.get("/api/auth/status").json()["user"]["pick_together"] is False
    assert sam_c.get("/api/play/people").json()["pick_together"] is False
    with SessionLocal() as db:
        assert db.get(models.User, sam_id).pick_together is None  # never chosen: follows the default
    # Nobody turned it on, so nobody is listed, for the admin too.
    assert admin_client.get("/api/play/people").json() == {
        "pick_together": False,
        "own_switch_needed": False,
        "people": [],
    }


def test_who_is_playing_lists_only_people_who_turned_it_on(app, admin_client):
    sam_id, _ = sam(app, admin_client)
    kid = member(app, admin_client)  # never turned it on
    listed = admin_client.get("/api/play/people").json()["people"]
    assert listed == [{"id": sam_id, "name": "sam"}]
    # Nobody lists themselves.
    assert kid.get("/api/play/people").json()["people"] == [{"id": sam_id, "name": "sam"}]


def test_someone_who_said_no_gets_the_same_answer_as_nobody(app, admin_client):
    setup_games()
    sam_id, sam_c = sam(app, admin_client, on=False)
    kid = member(app, admin_client)
    for path in ("/api/play", "/api/play/pick", "/api/play/choices"):
        no = kid.get(f"{path}?with={sam_id}")
        nobody = kid.get(f"{path}?with=999999")
        assert no.status_code == nobody.status_code == 404
        assert no.json() == nobody.json() == {"detail": NO_SUCH}
    # Switched off by an admin: the same, even after turning it on.
    sam_c.put("/api/me/pick-together", json={"on": True})
    assert admin_client.patch(f"/api/users/{sam_id}", json={"is_active": False}).status_code == 200
    assert kid.get(f"/api/play?with={sam_id}").json() == {"detail": NO_SUCH}


def test_an_admin_cannot_pick_with_someone_who_said_no(app, admin_client):
    setup_games()
    sam_id, sam_c = sam(app, admin_client, on=False)
    assert sam_c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"}).status_code == 200
    r = admin_client.get(f"/api/play?have=mine&with={sam_id}")
    assert r.status_code == 404 and r.json() == {"detail": NO_SUCH}
    assert admin_client.get(f"/api/play/pick?with={sam_id}").status_code == 404


def test_together_counts_everyones_shelf_and_finished_games(app, admin_client):
    setup_games()  # Tetris on the server, Zelda rated, Metroid unknown
    sam_id, sam_c = sam(app, admin_client)
    kid = member(app, admin_client)
    assert sam_c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"}).status_code == 200

    assert titles(kid.get("/api/play")) == ["Tetris"]
    assert titles(kid.get(f"/api/play?with={sam_id}")) == ["The Legend of Zelda", "Tetris"]
    assert titles(kid.get(f"/api/play?have=mine&with={sam_id}")) == ["The Legend of Zelda"]
    assert titles(kid.get("/api/play?have=mine")) == []

    # Sam finished Tetris: left out when picking together, unless asked.
    assert play(sam_c, "tetris", status="finished").status_code == 200
    assert titles(kid.get(f"/api/play?with={sam_id}")) == ["The Legend of Zelda"]
    assert titles(kid.get(f"/api/play?with={sam_id}&finished=show")) == ["The Legend of Zelda", "Tetris"]
    assert titles(kid.get("/api/play")) == ["Tetris"]
    # Naming yourself, or someone twice, changes nothing.
    me = kid.get("/api/auth/status").json()["user"]["id"]
    assert titles(kid.get(f"/api/play?with={me}&with={sam_id}&with={sam_id}")) == ["The Legend of Zelda"]


def test_turning_it_off_counts_at_once_for_an_open_pick(app, admin_client):
    setup_games()
    sam_id, sam_c = sam(app, admin_client)
    kid = member(app, admin_client)
    assert kid.get(f"/api/play/pick?with={sam_id}").status_code == 200
    assert sam_c.put("/api/me/pick-together", json={"on": False}).json() == {"pick_together": False}
    # The page kid already has open asks for Another: Sam is no longer used.
    assert kid.get(f"/api/play/pick?with={sam_id}&seen=nes/tetris").json() == {"detail": NO_SUCH}
    assert kid.get(f"/api/play?with={sam_id}&offset=50").json() == {"detail": NO_SUCH}
    assert kid.get("/api/play/people").json()["people"] == []


def test_too_many_people_is_refused(app, admin_client):
    kid = member(app, admin_client)
    many = "&".join(f"with={i}" for i in range(100, 111))
    assert kid.get(f"/api/play?{many}").status_code == 422


def test_my_data_says_whether_others_can_pick_with_me(app, admin_client):
    _, sam_c = sam(app, admin_client)
    data = sam_c.get("/api/me/export").json()
    assert data["profile"]["others_can_pick_games_with_me"] is True


def test_the_picker_needs_no_switch_of_their_own_by_default(app, admin_client):
    """Only the people whose games are used must have agreed (the owner's
    choice; models.PICKER_NEEDS_OWN_SWITCH)."""
    assert models.PICKER_NEEDS_OWN_SWITCH is False
    setup_games()
    sam_id, _ = sam(app, admin_client)
    kid = member(app, admin_client)  # never turned it on
    assert kid.get(f"/api/play?with={sam_id}").status_code == 200
    assert kid.get("/api/play/people").json()["own_switch_needed"] is False


def test_when_set_the_picker_needs_their_own_switch_too(app, admin_client, monkeypatch):
    monkeypatch.setattr(models, "PICKER_NEEDS_OWN_SWITCH", True)
    setup_games()
    sam_id, _ = sam(app, admin_client)
    kid = member(app, admin_client)
    assert kid.get("/api/play/people").json()["own_switch_needed"] is True
    for path in ("/api/play", "/api/play/pick", "/api/play/choices"):
        r = kid.get(f"{path}?with={sam_id}")
        assert r.status_code == 403
        assert "My account" in r.json()["detail"]
    # Alone, nothing changes.
    assert kid.get("/api/play").status_code == 200
    me = kid.get("/api/auth/status").json()["user"]["id"]
    assert kid.get(f"/api/play?with={me}").status_code == 200
    # With their own switch on, it works.
    assert kid.put("/api/me/pick-together", json={"on": True}).status_code == 200
    assert kid.get(f"/api/play?with={sam_id}").status_code == 200


def test_theirs_says_another_player_owns_it_and_owned_stays_yours(app, admin_client):
    setup_games()  # Tetris on the server
    sam_id, sam_c = sam(app, admin_client)
    kid = member(app, admin_client)
    assert sam_c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"}).status_code == 200
    games = {g["slug"]: g for g in kid.get(f"/api/play?with={sam_id}").json()["games"]}
    assert games["zelda"]["theirs"] is True and games["zelda"]["owned"] is False
    assert games["tetris"]["theirs"] is False
    # Alone, nobody else's marks are read.
    alone = {g["slug"]: g for g in kid.get("/api/play?have=all").json()["games"]}
    assert alone["zelda"]["theirs"] is False
    picked = kid.get(f"/api/play/pick?have=mine&with={sam_id}").json()["game"]
    assert picked["slug"] == "zelda" and picked["theirs"] is True
