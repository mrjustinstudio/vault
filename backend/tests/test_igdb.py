import json
import logging
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest

from thevault import connections
from thevault.config import settings
from thevault.db import SessionLocal
from thevault.models import Game, IgdbGame, IgdbImage, IgdbMatch, LoadRun, utcnow
from thevault.services import games, igdb, runner
from thevault.sources import http as net
from thevault.sources import igdb as source

from . import fake_lists as fl
from .conftest import client_for, make_user, sign_in
from .fake_igdb import CLIENT_ID, SECRET, FakeIgdb

KEY = {"client_id": CLIENT_ID, "client_secret": SECRET}


@pytest.fixture
def fake(monkeypatch, tmp_path) -> FakeIgdb:
    """The made-up lists read in, and a made-up IGDB to talk to."""
    f = FakeIgdb()
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(f.handle))
    monkeypatch.setattr(settings, "lists_dir", fl.write_all(tmp_path / "lists"))
    source.forget_signins()
    games.run()
    yield f
    source.forget_signins()


def matches() -> dict[str, tuple[int, str]]:
    with SessionLocal() as db:
        return {db.get(Game, m.game_id).slug: (m.igdb_id, m.how) for m in db.query(IgdbMatch).all()}


def last_run() -> LoadRun:
    with SessionLocal() as db:
        return db.query(LoadRun).filter(LoadRun.source == igdb.SOURCE).order_by(LoadRun.id.desc()).first()


# ---- names ----


def test_names_match_whatever_their_punctuation():
    assert igdb.match_key("Legend of Zelda, The - A Link to the Past") == igdb.match_key(
        "The Legend of Zelda: A Link to the Past"
    )
    assert igdb.match_key("Pokémon Stadium") == igdb.match_key("Pokemon Stadium")
    assert igdb.loose_key(igdb.match_key("Final Fantasy III")) == igdb.loose_key(
        igdb.match_key("Final Fantasy 3")
    )
    assert igdb.loose_key(igdb.match_key("Sonic & Knuckles")) == igdb.loose_key(
        igdb.match_key("Sonic and Knuckles")
    )


def test_loose_names_only_when_nothing_matches_as_is():
    ff3 = SimpleNamespace(id=1, title="Final Fantasy III", title_na=None, title_eu=None, title_jp=None)
    rows = [
        {"id": 10, "name": "Final Fantasy 3"},
        {"id": 11, "name": "Final Fantasy VI", "alternative_names": [{"name": "Final Fantasy III"}]},
    ]
    found = igdb.match([ff3], rows)
    # The exact other name wins over the loose main name.
    assert found[1][0]["id"] == 11 and found[1][1] == "other"
    found = igdb.match([ff3], rows[:1])
    assert found[1][0]["id"] == 10


def game(gid: int, title: str, **regional) -> SimpleNamespace:
    return SimpleNamespace(
        id=gid,
        title=title,
        title_na=regional.get("na"),
        title_eu=regional.get("eu"),
        title_jp=regional.get("jp"),
    )


def test_articles_at_the_end_in_other_languages():
    assert igdb.match_key("Affaire Morlov, L'") == igdb.match_key("L'Affaire Morlov")
    assert igdb.match_key("Clou!, Der") == igdb.match_key("Der Clou!")
    assert igdb.match_key("40 Principales, Los - Karaoke Party") == igdb.match_key(
        "Los 40 Principales: Karaoke Party"
    )
    # When IGDB leaves the article out, the loose form still finds it.
    assert igdb.loose_key(igdb.match_key("Affaire Morlov, L'")) == igdb.loose_key(
        igdb.match_key("Affaire Morlov")
    )
    # A comma that isn't an article stays as it is.
    assert igdb.match_key("Backgammon, Acey-Deucey") == "backgammon acey deucey"


def test_each_half_of_a_two_name_title_is_tried():
    golf = game(1, "Big Tournament Golf ~ Neo Turf Masters")
    assert igdb.game_titles(golf) == [
        "Big Tournament Golf ~ Neo Turf Masters",
        "Big Tournament Golf",
        "Neo Turf Masters",
    ]
    found = igdb.match([golf], [{"id": 10, "name": "Neo Turf Masters"}])
    assert found[1][0]["id"] == 10 and found[1][1] == "name"


def test_similar_names_match_when_there_is_only_one():
    games_here = [
        game(1, "007 - Agent Under Fire"),
        game(2, "Baseball Stars - Pocket Sports Series"),
        game(3, "Baseball"),
        game(4, "Arch Rivals"),
        game(5, "Final Fantasy"),
        game(6, "Tom Clancy's Rainbow Six - Rogue Spear + Mission Pack - Urban Operations"),
    ]
    rows = [
        {"id": 16, "name": "Tom Clancy's Rainbow Six"},
        {"id": 17, "name": "Tom Clancy's Rainbow Six: Rogue Spear"},
        {"id": 10, "name": "James Bond 007: Agent Under Fire"},
        {"id": 11, "name": "Baseball Stars"},
        {"id": 12, "name": "Videocart-12: Baseball"},
        {"id": 13, "name": "Arch Rivals: A Basketbrawl!"},
        {"id": 14, "name": "Final Fantasy"},
        {"id": 15, "name": "Final Fantasy: Mystic Quest"},
    ]
    found = {gid: (row["id"], how) for gid, (row, how) in igdb.match(games_here, rows).items()}
    assert found == {
        1: (10, "near"),
        2: (11, "near"),
        3: (12, "near"),
        4: (13, "near"),
        5: (14, "name"),
        # The pack goes to the game it starts with, not the series name in front.
        6: (17, "near"),
    }


def test_a_shorter_name_skips_old_games_sold_again_on_this_console():
    year = 365 * 24 * 3600
    psp, ps1 = 38, 7  # The PSP's first games in these rows: year 34.
    games_here = [
        game(1, "Crash Bandicoot - Gatchanko World"),
        game(2, "Corpse Party - Blood Covered - Repeated Fear"),
        game(3, "Kings of the Beach - Professional Beach Volleyball"),
        game(4, "Armored Core - Formula Front International"),
        game(5, "Slotter Mania 5 - Gekiuchi Shinzui!"),
        game(6, "Cake Mania - Baker's Challenge"),
    ]
    rows = [
        {"id": 9, "name": "Ridge Racers", "release_dates": [{"platform": psp, "date": 34 * year}]},
        # The 1996 game, on the PSP's store eleven years later.
        {
            "id": 10,
            "name": "Crash Bandicoot",
            "first_release_date": 26 * year,
            "release_dates": [{"platform": ps1, "date": 26 * year}, {"platform": psp, "date": 37 * year}],
        },
        # Made for the PSP.
        {"id": 11, "name": "Corpse Party", "release_dates": [{"platform": psp, "date": 41 * year}]},
        # Older than the PSP, but on it two years after it first came out: the same game.
        {
            "id": 12,
            "name": "Kings of the Beach",
            "first_release_date": 32 * year,
            "release_dates": [{"platform": psp, "date": 34 * year}],
        },
        # Years older than the PSP, with no date for it: most likely sold again.
        {"id": 13, "name": "Armored Core", "first_release_date": 27 * year},
        # No dates at all: nothing says it's older, so it counts.
        {"id": 14, "name": "Slotter Mania 5"},
        # First out after the PSP was, though IGDB has no PSP date for it.
        {"id": 15, "name": "Cake Mania", "first_release_date": 36 * year},
    ]
    found = {gid: (row["id"], how) for gid, (row, how) in igdb.match(games_here, rows, [psp]).items()}
    assert found == {2: (11, "near"), 3: (12, "near"), 5: (14, "near"), 6: (15, "near")}
    # Without the console's numbers (as in the other tests), dates aren't looked at.
    assert set(igdb.match(games_here, rows)) == {1, 2, 3, 4, 5, 6}


def test_the_console_comes_out_about_when_its_first_games_do():
    year = 365 * 24 * 3600
    rows = [{"id": i, "release_dates": [{"platform": 38, "date": (34 + i % 7) * year}]} for i in range(300)]
    rows.append({"id": 999, "release_dates": [{"platform": 38, "date": 3 * year}]})  # a mistyped year
    rows.append({"id": 1000, "release_dates": [{"platform": 7, "date": 20 * year}]})  # another console
    assert igdb._launch(rows, {38}) == 34 * year
    assert igdb._launch(rows, None) is None
    assert igdb._launch([], {38}) is None


def test_similar_names_are_left_alone_when_unsure():
    games_here = [
        # Two games here would share one IGDB game.
        game(1, "Pichu Bros. Mini - Skateboard"),
        game(2, "Pichu Bros. Mini - Netsukikyuu"),
        # The IGDB game already belongs to the game here with its exact name.
        game(3, "Super Tetris"),
        game(4, "Super Tetris - Special Edition"),
        # Two IGDB games fit.
        game(5, "World Cup Soccer"),
        # Too short to guess from.
        game(6, "Soccer"),
        game(7, "Golf"),
    ]
    rows = [
        {"id": 10, "name": "Pichu Bros. Mini"},
        {"id": 11, "name": "Super Tetris"},
        {"id": 12, "name": "Nintendo World Cup Soccer"},
        {"id": 13, "name": "Super World Cup Soccer"},
        {"id": 14, "name": "Super Soccer"},
        {"id": 15, "name": "Videocart-9: Golf"},
    ]
    found = {gid: (row["id"], how) for gid, (row, how) in igdb.match(games_here, rows).items()}
    assert found == {3: (11, "name")}


def test_a_console_without_a_number_is_found_by_name():
    known = {416: {"name": "64DD"}, 4: {"name": "Nintendo 64"}, 133: {"name": "Odyssey 2 / Videopac G7000"}}
    assert igdb.platforms_for("n64dd", known) == [416]
    assert igdb.platforms_for("n64", known) == [4]
    # A known number IGDB no longer has is left out, not guessed.
    assert igdb.platforms_for("nes", known) == []


# ---- Settings > Connections ----


def test_saving_the_twitch_key_checks_it_and_reads_igdb(admin_client, fake, caplog):
    caplog.set_level(logging.DEBUG)
    r = admin_client.put("/api/connections/igdb", json=KEY)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["igdb"] == {
        "client_id": CLIENT_ID,
        "client_id_from": "page",
        "key_set": True,
        "key_from": "page",
        "ready": True,
    }
    assert "Game details are loading now" in body["detail"]
    assert SECRET not in r.text
    # The secret goes in the body of the sign-in, never in an address or a log.
    assert all(SECRET not in u for u in fake.token_urls)
    assert all(SECRET in b for b in fake.token_bodies)
    assert SECRET not in caplog.text
    assert not any(t in caplog.text for t in fake.issued)
    # Saving started the reading.
    assert last_run().ok is True
    assert matches()["mega-man"] == (1001, "name")


def test_a_wrong_secret_is_not_saved(admin_client, fake):
    r = admin_client.put("/api/connections/igdb", json={**KEY, "client_secret": "wrong0123456789"})
    assert r.status_code == 400
    assert "Twitch turned the Client ID and secret down" in r.json()["detail"]
    assert "Nothing was saved" in r.json()["detail"]
    assert connections.igdb().ready is False
    assert fake.calls["games"] == 0


def test_the_key_must_look_like_one(admin_client, fake):
    r = admin_client.put(
        "/api/connections/igdb", json={"client_id": "has spaces in it", "client_secret": SECRET}
    )
    assert r.status_code == 422
    r = admin_client.put("/api/connections/igdb", json={"client_id": CLIENT_ID})
    assert r.status_code == 422
    assert fake.calls["token"] == 0


def test_only_admins_save_the_key(app, admin_client, fake):
    make_user(admin_client)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.put("/api/connections/igdb", json=KEY).status_code == 403
    assert kid.get("/api/data/status").status_code == 403


def test_removing_the_key(admin_client, fake):
    admin_client.put("/api/connections/igdb", json=KEY)
    body = admin_client.delete("/api/connections/igdb").json()
    assert body["igdb"]["ready"] is False and body["igdb"]["client_id"] is None
    r = admin_client.post("/api/data/igdb/refresh")
    assert r.status_code == 409
    assert "Settings > Connections > IGDB (Twitch)" in r.json()["detail"]


# ---- the reading ----


@pytest.fixture
def saved(fake, monkeypatch):
    monkeypatch.setattr(settings, "igdb_client_id", CLIENT_ID)
    monkeypatch.setattr(settings, "igdb_client_secret", SECRET)
    return fake


def test_games_are_matched_by_name_and_other_names(saved):
    run_id = igdb.run()
    with SessionLocal() as db:
        run = db.get(LoadRun, run_id)
        assert run.ok is True, run.error
    found = matches()
    assert found["mega-man"] == (1001, "name")  # not the re-release
    assert found["the-legend-of-zelda"] == (1010, "name")
    assert found["super-mario-bros"] == (1040, "name")
    assert found["1942"] == (1070, "name")
    assert found["tetris"] == (2001, "name")
    assert found["final-fantasy-vii"] == (3001, "name")
    assert found["resident-evil"] == (3002, "name")
    assert "mega-man-2" not in found
    with SessionLocal() as db:
        # Only matched IGDB games are kept.
        assert {g.id for g in db.query(IgdbGame).all()} == {1001, 1010, 1040, 1070, 2001, 3001, 3002}
        assert {(i.image_id, i.kind) for i in db.query(IgdbImage).all()} == {
            ("co1abc", "cover"),
            ("sc1abc", "screenshot"),
            ("sc2abc", "screenshot"),
            ("cotetris", "cover"),
        }


def test_a_japanese_name_finds_the_game(saved):
    # Rockman is a version of Mega Man here; rename the main title so only
    # the Japanese name can match.
    with SessionLocal() as db:
        g = db.query(Game).filter(Game.slug == "mega-man").one()
        g.title, g.title_na, g.title_eu = "Mega Man (renamed)", None, None
        g.title_jp = "Rockman"
        db.commit()
    igdb.run()
    assert matches()["mega-man"] == (1001, "other")


def test_reading_counts_and_unmatched_games(saved):
    igdb.run()
    counts = json.loads(last_run().counts)
    assert counts["consoles"] == 3
    assert counts["matched"] == counts["games"] - sum(
        c["games"] - c["matched"] for c in counts["per_console"]
    )
    nes = next(c for c in counts["per_console"] if c["name"] == "Nintendo Entertainment System")
    assert nes["platforms"] == ["Nintendo Entertainment System", "Family Computer"]
    assert counts["igdb_games"] == 7
    assert counts["near"] == sum(c["near"] for c in counts["per_console"])
    assert counts["match_version"] == igdb.MATCH_VERSION


def test_pages_of_500_are_read_in_order(saved):
    saved.limit = 2
    source_page = source.PAGE
    try:
        source.PAGE = 2
        igdb.run()
    finally:
        source.PAGE = source_page
    assert last_run().ok is True
    assert matches()["1942"] == (1070, "name")
    nes_pages = [b for b in saved.bodies if "platforms = (18,99)" in b]
    assert len(nes_pages) == 4 and "id > 0" in nes_pages[0] and "id > 1002" in nes_pages[1]


def test_fields_igdb_dropped_are_left_out(saved):
    saved.rejected = {"release_dates.release_region.region", "game_localizations.name"}
    igdb.run()
    run = last_run()
    assert run.ok is True, run.error
    assert "IGDB no longer gives names in other languages" in run.problems
    assert "release regions" not in run.problems  # the older field still works
    asked = [b for b in saved.bodies if "platforms = (" in b]
    assert asked and all("release_dates.region" in b and "game_localizations" not in b for b in asked)


def test_a_sign_in_that_ran_out_is_renewed(saved):
    with source.Igdb() as client:
        client.query("platforms", "fields id; limit 1;")
        saved.revoked.update(saved.issued)
        assert client.query("platforms", "fields id; limit 1;")
    assert len(saved.issued) == 2


def test_twitch_saying_no_stops_the_reading(saved, monkeypatch):
    monkeypatch.setattr(settings, "igdb_client_secret", "wrong0123456789")
    igdb.run()
    run = last_run()
    assert run.ok is False
    assert "Twitch turned the Client ID and secret down" in run.error


def test_a_console_that_fails_keeps_its_earlier_details(saved):
    igdb.run()
    real = saved._api

    def flaky(request):
        if "platforms = (7)" in request.content.decode():
            return httpx.Response(503)
        return real(request)

    saved._api = flaky
    igdb.run()
    run = last_run()
    assert run.ok is True
    assert "Couldn't read PlayStation" in run.problems
    assert matches()["final-fantasy-vii"] == (3001, "name")


def test_weekly_only_with_a_key(saved, monkeypatch):
    igdb.run()
    with SessionLocal() as db:
        row = db.query(LoadRun).filter(LoadRun.source == igdb.SOURCE).one()
        row.finished_at = row.started_at = utcnow() - timedelta(days=8)
        db.commit()
    assert runner.is_due(igdb.SOURCE) is True
    monkeypatch.setattr(settings, "igdb_client_id", None)
    assert runner.is_due(igdb.SOURCE) is False


def test_new_matching_reads_igdb_again(saved, monkeypatch):
    igdb.run()
    assert runner.is_due(igdb.SOURCE) is False
    monkeypatch.setattr(igdb, "MATCH_VERSION", igdb.MATCH_VERSION + 1)
    assert runner.is_due(igdb.SOURCE) is True
    igdb.run()
    assert runner.is_due(igdb.SOURCE) is False
    # A try that failed waits a day, as the weekly one does.
    monkeypatch.setattr(igdb, "MATCH_VERSION", igdb.MATCH_VERSION + 1)
    monkeypatch.setattr(settings, "igdb_client_secret", "wrong0123456789")
    igdb.run()
    assert last_run().ok is False
    assert runner.is_due(igdb.SOURCE) is False


# ---- pages ----


def game_page(client, console="nes", slug="mega-man"):
    r = client.get(f"/api/consoles/{console}/games/{slug}")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_game_page_shows_igdb_details(admin_client, saved):
    igdb.run()
    d = game_page(admin_client)["igdb"]
    assert d["name"] == "Mega Man" and d["how"] == "name"
    assert d["summary"] == "A robot fights robots."
    assert d["genres"] == ["Platform", "Adventure"]
    assert d["developers"] == ["Capcom"] and d["publishers"] == ["Capcom"]
    assert d["series"] == ["Mega Man"]
    assert d["scores"] == {"critics": {"score": 82, "count": 4}, "players": {"score": 77, "count": 210}}
    # Only this console's release dates, oldest first; the PC one is left out.
    assert d["releases"] == [{"region": "jp", "date": "Dec 17, 1987"}, {"region": "na", "date": "Dec 1987"}]
    assert d["players"] is None  # IGDB only says for the PC
    assert d["videos"] == [{"name": "Trailer", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}]
    assert d["url"] == "https://www.igdb.com/games/mega-man"
    # Pictures are on unless switched off.
    assert d["cover"]["big"] == "/api/pictures/igdb/cover_big/co1abc.jpg"
    assert len(d["screenshots"]) >= 1
    assert game_page(admin_client, slug="the-legend-of-zelda")["igdb"]["players"] == {
        "offline": 1,
        "offline_coop": 0,
        "online": 0,
        "online_coop": 0,
    }


def test_related_games_read_both_ways(admin_client, saved):
    mega = next(g for g in saved.games if g["id"] == 1001)
    zelda = next(g for g in saved.games if g["id"] == 1010)
    # Mega Man 2 (1080) isn't on the lists, so it can't show.
    mega["similar_games"] = [1010, 1080, 1040]
    zelda["remakes"] = [1001]
    igdb.run()
    rel = game_page(admin_client)["related"]
    assert [r["kind"] for r in rel] == ["remake_of", "similar"]
    assert [g["slug"] for g in rel[0]["games"]] == ["the-legend-of-zelda"]
    assert [g["slug"] for g in rel[1]["games"]] == ["the-legend-of-zelda", "super-mario-bros"]
    first = rel[1]["games"][0]
    assert first["console"] == {"slug": "nes", "name": "Nintendo Entertainment System", "short_name": "NES"}
    assert first["title"] == "The Legend of Zelda" and "cover" in first
    # The other way: Zelda lists Mega Man as its remake.
    back = game_page(admin_client, slug="the-legend-of-zelda")["related"]
    assert [(r["kind"], [g["slug"] for g in r["games"]]) for r in back] == [("remakes", ["mega-man"])]
    # A game with no links has none.
    assert game_page(admin_client, slug="1942")["related"] == []


def test_related_games_wait_for_a_reading_and_older_fields_do(saved, monkeypatch):
    saved.rejected = {"remakes"}
    igdb.run()
    run = last_run()
    assert run.ok is True and "related games" not in (run.problems or "")
    asked = [b for b in saved.bodies if "platforms = (" in b]
    assert asked and all("similar_games" in b and "remakes" not in b for b in asked)
    # A version that keeps more about each game reads IGDB again soon.
    assert runner.is_due(igdb.SOURCE) is False
    monkeypatch.setattr(igdb, "DETAIL_VERSION", igdb.DETAIL_VERSION + 1)
    assert runner.is_due(igdb.SOURCE) is True


def test_related_links_are_tidy():
    row = {
        "id": 5,
        "similar_games": [6, 7, 6, 5, True, "8", {"id": 9}],
        "dlcs": [10],
        "expansions": [10, 11],
        "version_parent": 4,
        "parent_game": None,
    }
    assert igdb.related(row) == [
        ("similar", 6),
        ("similar", 7),
        ("similar", 9),
        ("dlc", 10),
        ("dlc", 11),
        ("edition_of", 4),
    ]
    many = {"id": 1, "similar_games": list(range(100, 200))}
    assert len(igdb.related(many)) == igdb.MAX_RELATED


def test_a_game_without_a_match_has_no_details(admin_client, saved):
    igdb.run()
    with SessionLocal() as db:
        db.query(IgdbMatch).filter(IgdbMatch.igdb_id == 1040).delete()
        db.commit()
    assert game_page(admin_client, slug="super-mario-bros")["igdb"] is None


def test_pictures_are_on_until_switched_off(app, admin_client, saved):
    igdb.run()
    url = "/api/pictures/igdb/cover_big/co1abc.jpg"
    assert admin_client.get("/api/data/status").json()["igdb"]["pictures"] is True

    # Switched off: no pictures on the pages, and nothing is fetched.
    r = admin_client.put("/api/data/igdb/pictures", json={"on": False})
    assert r.json()["pictures"] is False
    d = game_page(admin_client)["igdb"]
    assert d["cover"] is None and d["screenshots"] == []
    rows = admin_client.get("/api/consoles/nes/games").json()["games"]
    assert all(g["cover"] is None and g["poster"] is None for g in rows)
    assert admin_client.get(url).status_code == 404
    assert saved.calls["image"] == 0

    r = admin_client.put("/api/data/igdb/pictures", json={"on": True})
    assert r.json()["pictures"] is True
    d = game_page(admin_client)["igdb"]
    assert d["cover"] == {"small": "/api/pictures/igdb/cover_small/co1abc.jpg", "big": url}
    assert d["screenshots"][0] == {
        "med": "/api/pictures/igdb/screenshot_med/sc1abc.jpg",
        "big": "/api/pictures/igdb/screenshot_big/sc1abc.jpg",
    }
    rows = admin_client.get("/api/consoles/nes/games").json()["games"]
    assert (
        next(g for g in rows if g["slug"] == "mega-man")["cover"]
        == "/api/pictures/igdb/cover_small/co1abc.jpg"
    )
    assert next(g for g in rows if g["slug"] == "super-mario-bros")["cover"] is None
    # The poster grid gets the bigger cover, on both game lists.
    assert next(g for g in rows if g["slug"] == "mega-man")["poster"] == url
    admin_client.put("/api/consoles/nes/games/mega-man/mark", json={"mark": "own"})
    mine = admin_client.get("/api/me/games", params={"list": "own"}).json()["games"]
    assert [(g["slug"], g["poster"]) for g in mine] == [("mega-man", url)]

    # Downloaded once, then served from this server.
    r = admin_client.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.content.endswith(b"cover_big/co1abc")
    assert admin_client.get(url).status_code == 200
    assert saved.calls["image"] == 1
    status = admin_client.get("/api/data/status").json()["igdb"]
    assert status["pictures"] is True and status["cache"]["files"] == 1

    # Signed-out visitors get nothing.
    with client_for(app) as stranger:
        assert stranger.get(url).status_code == 401


@pytest.mark.parametrize(
    "path",
    [
        "/api/pictures/igdb/cover_big/unknown1.jpg",  # not a matched game's picture
        "/api/pictures/igdb/screenshot_big/co1abc.jpg",  # a cover at a screenshot size
        "/api/pictures/igdb/t_1080p/co1abc.jpg",  # a size pages don't use
        "/api/pictures/igdb/cover_big/..%2F..%2Fvault.db.jpg",
    ],
)
def test_only_known_pictures_at_known_sizes(admin_client, saved, path):
    igdb.run()
    admin_client.put("/api/data/igdb/pictures", json={"on": True})
    assert admin_client.get(path).status_code == 404
    assert saved.calls["image"] == 0


def test_a_picture_igdb_cannot_send_is_a_404(admin_client, saved):
    igdb.run()
    admin_client.put("/api/data/igdb/pictures", json={"on": True})
    saved.pictures_down = True
    assert admin_client.get("/api/pictures/igdb/cover_small/co1abc.jpg").status_code == 404


def test_emptying_the_picture_cache(admin_client, saved):
    igdb.run()
    admin_client.put("/api/data/igdb/pictures", json={"on": True})
    admin_client.get("/api/pictures/igdb/cover_small/co1abc.jpg")
    admin_client.get("/api/pictures/igdb/cover_small/cotetris.jpg")
    body = admin_client.delete("/api/data/igdb/pictures").json()
    assert body["emptied"]["files"] == 2
    assert body["cache"] == {"files": 0, "bytes": 0}
    # Opened again, it's fetched again.
    assert admin_client.get("/api/pictures/igdb/cover_small/co1abc.jpg").status_code == 200
    assert saved.calls["image"] == 3


def test_status_shows_igdb(admin_client, fake):
    s = admin_client.get("/api/data/status").json()
    assert s["igdb"]["igdb_set"] is False
    assert s["igdb"]["pictures"] is True
    assert s["igdb"]["cache"] == {"files": 0, "bytes": 0}
    assert s["totals"]["with_details"] == 0


def test_saved_pictures_stop_at_a_size_and_each_is_fetched_once(admin_client, saved, monkeypatch):
    """Part C: the oldest saved pictures go past the limit, two people
    opening one picture at once fetch it once, and no .part file stays."""
    import os
    import threading
    import time as clock

    from thevault.sources import igdb as source

    igdb.run()
    admin_client.put("/api/data/igdb/pictures", json={"on": True})
    monkeypatch.setattr(igdb, "_saved_bytes", None)
    real = source.download_picture

    def slow(size, image_id):
        clock.sleep(0.2)
        return real(size, image_id)

    monkeypatch.setattr(source, "download_picture", slow)
    url = "/api/pictures/igdb/cover_small/co1abc.jpg"
    answers = []
    both = [
        threading.Thread(target=lambda: answers.append(admin_client.get(url).status_code)) for _ in range(2)
    ]
    for t in both:
        t.start()
    for t in both:
        t.join()
    assert answers == [200, 200] and saved.calls["image"] == 1

    first = igdb.cache_dir() / "cover_small" / "co1abc.jpg"
    os.utime(first, (1, 1))  # saved long ago
    stale = first.with_name("x.jpg.1.2.part")
    stale.write_bytes(b"half")
    os.utime(stale, (1, 1))
    monkeypatch.setattr(igdb, "_saved_bytes", None)
    monkeypatch.setattr(igdb, "CACHE_LIMIT", first.stat().st_size + 1)
    assert admin_client.get("/api/pictures/igdb/cover_small/cotetris.jpg").status_code == 200
    assert not first.exists() and not stale.exists()
    assert (igdb.cache_dir() / "cover_small" / "cotetris.jpg").exists()


def test_a_picture_that_cannot_be_saved_is_a_404(admin_client, saved, monkeypatch):
    igdb.run()
    admin_client.put("/api/data/igdb/pictures", json={"on": True})

    def full(self, data):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(type(igdb.cache_dir()), "write_bytes", full)
    assert admin_client.get("/api/pictures/igdb/cover_small/co1abc.jpg").status_code == 404
    assert not [p for p in igdb.cache_dir().rglob("*.part")]


def test_only_igdb_links_and_one_line_errors():
    import httpx

    from thevault.sources import igdb as source

    assert igdb.igdb_link("https://www.igdb.com/games/tetris") == "https://www.igdb.com/games/tetris"
    for bad in ("javascript:alert(1)", "https://www.igdb.com.example/x", "http://www.igdb.com/x", None, 5):
        assert igdb.igdb_link(bad) is None
    said = source._said(httpx.Response(400, text="bad\nERROR fake line\r\n\x1b[31m"))
    assert said == "bad ERROR fake line [31m"
    said = source._said(httpx.Response(400, json=[{"title": "Syntax\nError", "cause": "x"}]))
    assert said == "Syntax Error x"
