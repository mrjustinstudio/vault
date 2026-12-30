"""The facts the game filters read (services/facts.py), and saying whether
an owned game is on the shelf or a file (schema 6)."""

import pytest
from sqlalchemy import select

from thevault import models
from thevault.db import SessionLocal
from thevault.services import facts, igdb

from .test_igdb import fake, saved  # noqa: F401  (fixtures)
from .test_plays import add_games

NES = {18}


def mm(**extra) -> dict:
    """igdb.detail's shape for one made-up game."""
    return {
        "releases": [],
        "modes": [],
        "genres": [],
        "themes": [],
        "players": [],
        "scores": {"critics": None, "players": None},
        **extra,
    }


# ---- working out one game ----


def test_no_game_modes_says_nothing_about_players():
    f, tags = facts.work_out(mm(), NES)
    assert f["single"] is None and f["multiplayer"] is None and f["coop"] is None
    assert f["max_players"] is None and tags == []


def test_one_player_only_is_a_no_for_multiplayer():
    f, tags = facts.work_out(mm(modes=["Single player"]), NES)
    assert (f["single"], f["multiplayer"], f["coop"]) == (True, False, False)
    assert tags == [("mode", "Single player")]


def test_developers_and_series_are_tags_for_the_suggestions():
    _, tags = facts.work_out(
        mm(genres=["Platform"], developers=["Nintendo R&D4", " "], series=["Mario", "Super Mario", "Mario"]),
        NES,
    )
    assert tags == [
        ("genre", "Platform"),
        ("dev", "Nintendo R&D4"),
        ("series", "Mario"),
        ("series", "Super Mario"),
    ]


@pytest.mark.parametrize("mode", ["Multiplayer", "Split screen", "Co-operative"])
def test_any_multiplayer_mode_is_a_yes(mode):
    f, _ = facts.work_out(mm(modes=["Single player", mode]), NES)
    assert f["multiplayer"] is True and f["coop"] is (mode == "Co-operative")


def test_exact_counts_only_for_this_consoles_platforms():
    players = [
        {"platform": 6, "offlinemax": 4, "offlinecoopmax": None},
        {"platform": 18, "offlinemax": 2, "offlinecoopmax": 2},
    ]
    f, _ = facts.work_out(mm(modes=["Single player"], players=players), NES)
    # The PC's four don't count for the NES; two on the NES say multiplayer.
    assert (f["max_players"], f["coop_players"], f["multiplayer"], f["coop"]) == (2, 2, True, True)
    # A count without a platform counts everywhere; online play doesn't.
    f, _ = facts.work_out(mm(players=[{"platform": None, "offlinemax": 3, "onlinemax": 8}]), NES)
    assert f["max_players"] == 3 and f["multiplayer"] is True and f["single"] is None
    f, _ = facts.work_out(mm(players=[{"platform": 18, "onlinemax": 8}]), NES)
    assert f["max_players"] is None and f["multiplayer"] is None


def test_release_days_only_when_known_to_the_day():
    releases = [
        {"platform": 18, "date": "Dec 17, 1987", "when": 566697600, "region": "jp"},
        {"platform": 18, "date": "Dec 1987", "when": 567993600, "region": "na"},
        {"platform": 18, "date": "Sep 1, 1988", "when": 589075200, "region": "world"},
        {"platform": 6, "date": "Mar 13, 1980", "when": 321753600, "region": "eu"},
    ]
    f, _ = facts.work_out(mm(releases=releases, first_release="1980-03-13"), NES)
    assert f["year"] == 1987
    assert f["released"] == "1987-12-17" and f["released_jp"] == "1987-12-17"
    # "Dec 1987" isn't to the day; the worldwide day counts for every region.
    assert f["released_na"] == "1988-09-01" and f["released_eu"] == "1988-09-01"


def test_a_year_from_the_first_release_when_this_console_has_none():
    f, _ = facts.work_out(mm(first_release="1991-05-02"), NES)
    assert f["year"] == 1991 and f["released"] is None


def test_scores_need_a_count_and_a_sensible_number():
    f, _ = facts.work_out(
        mm(scores={"critics": {"score": 82, "count": 4}, "players": {"score": 77, "count": 0}}), NES
    )
    assert (f["critic_score"], f["critic_count"], f["user_score"], f["user_count"]) == (82, 4, None, None)
    f, _ = facts.work_out(mm(scores={"critics": {"score": 130, "count": 4}, "players": "odd"}), NES)
    assert f["critic_score"] is None and f["user_score"] is None


def test_tags_are_kept_once_each():
    _, tags = facts.work_out(mm(genres=["Platform", "Platform", " "], themes=["Action"]), NES)
    assert tags == [("genre", "Platform"), ("theme", "Action")]


# ---- filled after an IGDB reading, and rebuilt when the way changes ----


def facts_of(slug: str) -> models.GameFacts | None:
    with SessionLocal() as db:
        g = db.scalar(select(models.Game).where(models.Game.slug == slug))
        return db.get(models.GameFacts, g.id)


def tags_of(slug: str) -> set[tuple[str, str]]:
    with SessionLocal() as db:
        g = db.scalar(select(models.Game).where(models.Game.slug == slug))
        return {
            (t.kind, t.name) for t in db.scalars(select(models.GameTag).where(models.GameTag.game_id == g.id))
        }


def slug_of(title: str) -> str:
    with SessionLocal() as db:
        return db.scalar(select(models.Game.slug).where(models.Game.title == title))


def test_an_igdb_reading_fills_the_facts(saved):  # noqa: F811
    igdb.run()
    mega = facts_of(slug_of("Mega Man"))
    assert mega is not None
    assert (mega.year, mega.released, mega.released_jp, mega.released_na) == (
        1987,
        "1987-12-17",
        "1987-12-17",
        None,
    )
    assert (mega.single, mega.multiplayer, mega.coop) == (True, False, False)
    # Four players is the PC version's count, not the NES one's.
    assert mega.max_players is None
    assert (mega.critic_score, mega.critic_count, mega.user_score, mega.user_count) == (82, 4, 77, 210)
    assert tags_of(slug_of("Mega Man")) == {
        ("genre", "Platform"),
        ("genre", "Adventure"),
        ("mode", "Single player"),
        ("dev", "Capcom"),
        ("series", "Mega Man"),
    }
    zelda = facts_of(slug_of("The Legend of Zelda"))
    assert zelda.single is None and zelda.multiplayer is None and zelda.max_players == 1


def test_a_game_without_a_match_has_no_facts(saved):  # noqa: F811
    igdb.run()
    with SessionLocal() as db:
        matched = set(db.scalars(select(models.IgdbMatch.game_id)))
        with_facts = set(db.scalars(select(models.GameFacts.game_id)))
        assert with_facts == matched and db.scalar(
            select(models.Game.id).where(models.Game.id.not_in(matched))
        )


def test_rebuilt_at_start_only_when_made_another_way(saved, monkeypatch):  # noqa: F811
    igdb.run()
    with SessionLocal() as db:
        db.execute(models.GameFacts.__table__.delete())
        db.commit()
        assert facts.stale(db)
        assert facts.ensure(db) is True
        count = db.query(models.GameFacts).count()
        assert count > 0 and not facts.stale(db)
        assert facts.ensure(db) is False
    monkeypatch.setattr(facts, "FACTS_VERSION", facts.FACTS_VERSION + 1)
    with SessionLocal() as db:
        assert facts.stale(db) and facts.ensure(db) is True
        assert db.query(models.GameFacts).count() == count


def test_details_that_arent_json_give_an_empty_row():
    add_games()
    with SessionLocal() as db:
        nes = db.scalar(select(models.Console))
        nes.igdb_platforms = "18"
        g = db.scalar(select(models.Game).where(models.Game.slug == "zelda"))
        db.add(models.IgdbGame(id=5, name="The Legend of Zelda", data="{not json"))
        db.flush()
        db.add(models.IgdbMatch(game_id=g.id, console_id=nes.id, igdb_id=5, how="name"))
        db.flush()
        assert facts.for_consoles(db, [nes]) == 1
        row = db.get(models.GameFacts, g.id)
        assert row.year is None and row.multiplayer is None


# ---- on the shelf or a file ----


def put(client, game, **body):
    r = client.put(f"/api/consoles/nes/games/{game}/mark", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_own_says_shelf_or_file_and_keeps_it(admin_client):
    add_games()
    assert put(admin_client, "zelda", mark="own")["form"] is None
    assert put(admin_client, "zelda", mark="own", form="shelf")["form"] == "shelf"
    # Left out, it stays; null says nothing.
    assert put(admin_client, "zelda", mark="own")["form"] == "shelf"
    assert put(admin_client, "zelda", mark="own", form=None)["form"] is None
    assert put(admin_client, "zelda", mark="own", form="file")["form"] == "file"
    # Want, or no mark, has no form, and owning again starts from nothing.
    assert put(admin_client, "zelda", mark="want", form="shelf")["form"] is None
    assert put(admin_client, "zelda", mark="own")["form"] is None
    put(admin_client, "zelda", mark="own", form="shelf")
    assert put(admin_client, "zelda", mark=None)["form"] is None
    with SessionLocal() as db:
        assert db.query(models.Mark).count() == 0
    r = admin_client.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own", "form": "boxed"})
    assert r.status_code == 422


def test_a_database_made_before_schema_6_says_nothing_about_shelf_or_file():
    # tests/test_migrations.py upgrades a 0.9.0 database; its marks come with no form.
    from .test_migrations import DUMP_090

    assert (
        "form" not in DUMP_090.read_text(encoding="utf-8").split("CREATE TABLE marks", 1)[1].split(");", 1)[0]
    )


def test_a_backup_leaves_the_facts_out_and_keeps_shelf_or_file(admin_client, saved, tmp_path):  # noqa: F811
    from thevault.services import backups

    from .test_backups import count, db_in

    igdb.run()
    mega = slug_of("Mega Man")
    put(admin_client, mega, mark="own", form="shelf")
    with SessionLocal() as db:
        assert db.query(models.GameFacts).count() and db.query(models.GameTag).count()
    made = backups.make("manual")
    con = db_in((backups.folder() / made["name"]).read_bytes(), tmp_path)
    # Worked out again from IGDB's details, which a backup leaves out too.
    assert count(con, "game_facts") == 0 and count(con, "game_tags") == 0 and count(con, "igdb_games") == 0
    assert con.execute("SELECT status, form FROM marks").fetchall() == [("own", "shelf")]
    con.close()
