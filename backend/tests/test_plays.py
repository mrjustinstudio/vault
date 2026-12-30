"""Play status per profile: playing / finished / backlog / dropped, with days."""

from datetime import date, timedelta

from thevault import models
from thevault.db import SessionLocal

from .conftest import client_for, make_user, sign_in


def add_games() -> None:
    with SessionLocal() as db:
        nes = models.Console(
            slug="nes",
            name="Nintendo Entertainment System",
            short_name="NES",
            kind="home",
            generation=3,
            maker_name="Nintendo",
        )
        db.add(nes)
        db.flush()
        for key, title in (("tetris", "Tetris"), ("zelda", "The Legend of Zelda"), ("metroid", "Metroid")):
            db.add(
                models.Game(
                    console_id=nes.id,
                    list_key=key,
                    slug=key,
                    title=title,
                    sort_title=key,
                    regions="USA",
                    in_na=True,
                    source="nointro",
                )
            )
        db.commit()


def play(c, game, **body):
    return c.put(
        f"/api/consoles/nes/games/{game}/play", json={"started_on": None, "finished_on": None, **body}
    )


def test_set_change_and_clear_a_play_status(admin_client):
    add_games()
    r = play(admin_client, "zelda", status="finished", started_on="2026-12-01", finished_on="2026-12-20")
    assert r.status_code == 200
    assert r.json()["play"] == {
        "status": "finished",
        "started_on": "2026-12-01",
        "finished_on": "2026-12-20",
        "rating": None,
    }
    # Own/want stay apart from it.
    assert r.json()["mark"] is None

    page = admin_client.get("/api/consoles/nes/games/zelda").json()
    assert page["play"]["status"] == "finished"

    r = play(admin_client, "zelda", status="playing", started_on="2026-12-21")
    assert r.json()["play"] == {
        "status": "playing",
        "started_on": "2026-12-21",
        "finished_on": None,
        "rating": None,
    }
    with SessionLocal() as db:
        assert db.query(models.Play).count() == 1

    assert play(admin_client, "zelda", status=None).json()["play"] is None
    with SessionLocal() as db:
        assert db.query(models.Play).count() == 0
    assert play(admin_client, "nope", status="playing").status_code == 404


def test_days_must_make_sense(admin_client):
    add_games()
    r = play(admin_client, "tetris", status="finished", started_on="2026-12-20", finished_on="2026-12-01")
    assert r.status_code == 422 and r.json()["detail"] == "The finish day can't be before the start day."
    later = (date.today() + timedelta(days=5)).isoformat()
    assert play(admin_client, "tetris", status="playing", started_on=later).status_code == 422
    assert play(admin_client, "tetris", status="playing", started_on="1900-01-01").status_code == 422
    assert play(admin_client, "tetris", status="kinda").status_code == 422
    assert play(admin_client, "tetris", status="backlog").status_code == 200


def test_each_profile_has_its_own_and_lists_filter_by_it(app, admin_client):
    add_games()
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    play(admin_client, "tetris", status="playing")
    play(admin_client, "zelda", status="backlog")
    play(admin_client, "metroid", status="backlog")
    play(kid, "metroid", status="dropped")

    titles = lambda c, q: [g["title"] for g in c.get(f"/api/consoles/nes/games?{q}").json()["games"]]  # noqa: E731
    assert titles(admin_client, "play=backlog") == ["Metroid", "The Legend of Zelda"]
    assert titles(admin_client, "play=playing") == ["Tetris"]
    assert titles(kid, "play=backlog") == []
    assert titles(kid, "play=dropped") == ["Metroid"]
    assert admin_client.get("/api/consoles/nes/games?play=soon").status_code == 422

    mine = admin_client.get("/api/me/games?list=backlog").json()
    assert [g["title"] for g in mine["games"]] == ["Metroid", "The Legend of Zelda"]
    assert mine["play_counts"] == {"playing": 1, "backlog": 2}
    assert mine["games"][0]["play"]["status"] == "backlog"
    assert kid.get("/api/me/games?list=dropped").json()["play_counts"] == {"dropped": 1}


def test_play_status_needs_sign_in_and_goes_with_the_profile(app, admin_client):
    add_games()
    assert play(client_for(app), "tetris", status="playing").status_code == 401
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    play(kid, "tetris", status="playing")
    kid_id = next(u["id"] for u in admin_client.get("/api/users").json() if u["username"] == "kid")
    admin_client.delete(f"/api/users/{kid_id}")
    with SessionLocal() as db:
        assert db.query(models.Play).count() == 0
