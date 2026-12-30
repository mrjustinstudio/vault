"""What should we play? (/api/play, services/picking.py)."""

from thevault import models
from thevault.db import SessionLocal

from .conftest import make_user, sign_in
from .test_plays import add_games, play

MEMBER = ("kid", "first password 1")


def facts(slug, *, genres=(), themes=(), critic=None, critics=0, players=None, raters=0, **f) -> None:
    """Gives a game IGDB facts, as services/facts.py would."""
    with SessionLocal() as db:
        g = db.query(models.Game).filter_by(slug=slug).one()
        igdb_id = 1000 + g.id
        db.add(models.IgdbGame(id=igdb_id, name=g.title))
        db.flush()
        db.add(
            models.GameFacts(
                game_id=g.id,
                console_id=g.console_id,
                igdb_id=igdb_id,
                critic_score=critic,
                critic_count=critics or None,
                user_score=players,
                user_count=raters or None,
                **f,
            )
        )
        for name in genres:
            db.add(models.GameTag(game_id=g.id, kind="genre", name=name))
        for name in themes:
            db.add(models.GameTag(game_id=g.id, kind="theme", name=name))
        db.commit()


def on_server(*slugs) -> None:
    with SessionLocal() as db:
        for slug in slugs:
            g = db.query(models.Game).filter_by(slug=slug).one()
            db.add(models.ServerGame(game_id=g.id, console_id=g.console_id, status=models.SERVER_OWNED))
        db.commit()


def member(app, admin_client):
    make_user(admin_client, *MEMBER, must_change_password=False)
    return sign_in(app, *MEMBER)


def titles(r) -> list[str]:
    assert r.status_code == 200, r.text
    return [g["title"] for g in r.json()["games"]]


def setup_games():
    """Tetris: one player, puzzle, on the server. Zelda: one player,
    adventure with a fantasy theme, rated well. Metroid: nothing known."""
    add_games()
    facts("tetris", genres=["Puzzle"], single=True, multiplayer=False, coop=False, critic=80, critics=10)
    facts("zelda", genres=["Adventure"], themes=["Fantasy"], single=True, critic=95, critics=30)
    on_server("tetris")


def test_only_what_we_have_by_default(app, admin_client):
    setup_games()
    c = member(app, admin_client)
    assert titles(c.get("/api/play")) == ["Tetris"]
    assert c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"}).status_code == 200
    # Best score first: Zelda's 95 over Tetris's 80.
    assert titles(c.get("/api/play")) == ["The Legend of Zelda", "Tetris"]
    assert titles(c.get("/api/play?have=server")) == ["Tetris"]
    assert titles(c.get("/api/play?have=mine")) == ["The Legend of Zelda"]
    # Everything: Metroid has no score, so it comes last.
    assert titles(c.get("/api/play?have=all")) == ["The Legend of Zelda", "Tetris", "Metroid"]


def test_someone_elses_marks_and_plays_never_count(app, admin_client):
    setup_games()
    c = member(app, admin_client)
    # The admin owns Zelda and finished Tetris: the member still sees only Tetris.
    assert admin_client.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"}).status_code == 200
    assert play(admin_client, "tetris", status="finished").status_code == 200
    assert titles(c.get("/api/play")) == ["Tetris"]
    assert titles(admin_client.get("/api/play")) == ["The Legend of Zelda"]


def test_finished_games_are_left_out_unless_asked(app, admin_client):
    setup_games()
    c = member(app, admin_client)
    assert play(c, "tetris", status="finished").status_code == 200
    assert titles(c.get("/api/play")) == []
    assert titles(c.get("/api/play?finished=show")) == ["Tetris"]


def test_players_and_moods_count_what_they_cant_judge(app, admin_client):
    setup_games()
    c = member(app, admin_client)
    r = c.get("/api/play?have=all&players=one")
    assert titles(r) == ["The Legend of Zelda", "Tetris"]
    assert r.json()["unknown"] == {"players": 1}  # Metroid: IGDB doesn't say
    r = c.get("/api/play?have=all&players=two")
    # Tetris is a known no; Zelda and Metroid are unknown, never counted as no.
    assert titles(r) == [] and r.json()["unknown"] == {"players": 2}
    r = c.get("/api/play?have=all&mood=story")
    assert titles(r) == ["The Legend of Zelda"] and r.json()["unknown"] == {"mood": 1}
    r = c.get("/api/play?have=all&mood=relaxed")
    assert titles(r) == ["Tetris"]
    assert titles(c.get("/api/play?have=all&genre=Adventure")) == ["The Legend of Zelda"]
    assert titles(c.get("/api/play?have=all&genre=Adventure&genre=Puzzle")) == []


def test_four_players_needs_an_exact_count(app, admin_client):
    add_games()
    facts("tetris", multiplayer=True, max_players=4)
    facts("zelda", multiplayer=True)  # more than one, but how many isn't known
    c = member(app, admin_client)
    r = c.get("/api/play?have=all&players=four")
    assert titles(r) == ["Tetris"] and r.json()["unknown"] == {"players": 2}
    assert titles(c.get("/api/play?have=all&players=two")) == ["Tetris", "The Legend of Zelda"]


def test_a_few_ratings_cant_put_a_game_first(app, admin_client):
    add_games()
    facts("tetris", critic=100, critics=1)
    facts("zelda", critic=90, critics=40, players=88, raters=500)
    c = member(app, admin_client)
    r = c.get("/api/play?have=all")
    assert titles(r)[:2] == ["The Legend of Zelda", "Tetris"]
    scores = {g["title"]: g["score"] for g in r.json()["games"]}
    assert scores["Tetris"] == 75 and 88 <= scores["The Legend of Zelda"] <= 90
    assert scores["Metroid"] is None


def test_pick_for_me_skips_the_ones_shown_then_starts_over(app, admin_client):
    setup_games()
    c = member(app, admin_client)
    r = c.get("/api/play/pick?have=all")
    assert r.status_code == 200 and r.json()["total"] == 3
    seen = [f"nes/{r.json()['game']['slug']}"]
    for _ in range(2):
        r = c.get("/api/play/pick", params={"have": "all", "seen": seen})
        assert r.json()["again"] is False and f"nes/{r.json()['game']['slug']}" not in seen
        seen.append(f"nes/{r.json()['game']['slug']}")
    r = c.get("/api/play/pick", params={"have": "all", "seen": seen})
    assert r.json()["again"] is True and r.json()["game"] is not None
    # Nothing matches: no game, and no error.
    r = c.get("/api/play/pick?have=mine")
    assert r.status_code == 200 and r.json()["game"] is None and r.json()["total"] == 0
    # Odd seen values are skipped.
    assert c.get("/api/play/pick", params={"seen": ["", "x", "a/b/c", "nes/nope"]}).status_code == 200


def test_choices_lists_genres_among_what_we_have(app, admin_client):
    setup_games()
    c = member(app, admin_client)
    r = c.get("/api/play/choices")
    assert r.status_code == 200
    assert r.json()["genres"] == [{"name": "Puzzle", "games": 1}]
    assert "story" in r.json()["moods"]
    r = c.get("/api/play/choices?have=all")
    assert {g["name"] for g in r.json()["genres"]} == {"Puzzle", "Adventure"}


def test_needs_sign_in_and_checks_its_values(app, admin_client, client):
    setup_games()
    c = member(app, admin_client)
    assert c.get("/api/play?players=nine").status_code == 422
    assert c.get("/api/play?mood=angry").status_code == 422
    assert c.get("/api/play?limit=101").status_code == 422
    assert c.get("/api/play", params={"genre": ["x"] * 11}).status_code == 422
    assert c.get("/api/play", params={"genre": "y" * 500}).status_code == 200
    from .conftest import client_for

    with client_for(app) as signed_out:
        for path in ("/api/play", "/api/play/pick", "/api/play/choices"):
            assert signed_out.get(path).status_code == 401


def test_unlicensed_games_we_have_can_be_picked(app, admin_client):
    add_games()
    with SessionLocal() as db:
        db.query(models.Game).filter_by(slug="metroid").one().unlicensed = True
        db.commit()
    on_server("metroid")
    c = member(app, admin_client)
    assert titles(c.get("/api/play")) == ["Metroid"]
    assert titles(c.get("/api/play?have=server")) == ["Metroid"]
    # The whole catalog leaves unlicensed games out, as the console lists do.
    assert "Metroid" not in titles(c.get("/api/play?have=all"))
