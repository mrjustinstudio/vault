import json
import os
from unittest.mock import ANY

import pytest
from sqlalchemy import select

from thevault.config import settings
from thevault.db import SessionLocal
from thevault.models import Game, GameVersion, LoadRun
from thevault.services import games, runner
from thevault.sources import datfiles

from . import fake_lists as fl
from .conftest import client_for, make_user, sign_in


@pytest.fixture
def lists(tmp_path, monkeypatch):
    folder = fl.write_all(tmp_path / "lists")
    monkeypatch.setattr(settings, "lists_dir", folder)
    return folder


def load() -> LoadRun:
    with SessionLocal() as db:
        return db.get(LoadRun, games.run())


def game(slug: str, console: str = "nes") -> Game:
    from thevault.models import Console

    with SessionLocal() as db:
        cid = db.scalar(select(Console.id).where(Console.slug == console))
        return db.scalar(select(Game).where(Game.console_id == cid, Game.slug == slug))


# --- reading list files ---------------------------------------------------


@pytest.mark.parametrize(
    "name, base, regions, languages, revision, flags",
    [
        ("Mega Man (USA)", "Mega Man", ("USA",), (), None, set()),
        ("Mega Man (Europe) (Rev 1)", "Mega Man", ("Europe",), (), "Rev 1", set()),
        ("1942 (Japan, USA) (En)", "1942", ("Japan", "USA"), ("En",), None, set()),
        ("Tetris (USA) (Unl)", "Tetris", ("USA",), (), None, {"unlicensed"}),
        ("Mega Man (USA) (Beta)", "Mega Man", ("USA",), (), None, {"beta"}),
        ("Duck Hunt (World) (Demo) (Kiosk)", "Duck Hunt", ("World",), (), None, {"demo"}),
        ("[BIOS] Family Computer Disk System (Japan)", "Family Computer Disk System", ("Japan",), (), None,
         {"program"}),
        ("Tekken Tag Tournament (Europe) (En,Fr,De,Es,It) (v2.00)", "Tekken Tag Tournament", ("Europe",),
         ("En", "Fr", "De", "Es", "It"), "v2.00", set()),
        ("Final Fantasy VII (USA) (Disc 1)", "Final Fantasy VII", ("USA",), (), None, set()),
        ("Untitled", "Untitled", ("Unknown",), (), None, set()),
    ],
)  # fmt: skip
def test_entry_names(name, base, regions, languages, revision, flags):
    info = datfiles.parse_name(name)
    assert (info.base, info.regions, info.languages, info.revision, set(info.not_a_game)) == (
        base,
        regions,
        languages,
        revision,
        flags,
    )


def test_redump_categories_that_are_not_games():
    assert datfiles.parse_name("Sampler (USA)", "Demos").not_a_game == {"not a game"}
    assert datfiles.parse_name("Movie (USA)", "Video").not_a_game == {"not a game"}
    assert not datfiles.parse_name("Game (USA)", "Games").not_a_game


def test_titles_and_sorting():
    assert datfiles.display_title("Legend of Zelda, The - A Link to the Past") == (
        "The Legend of Zelda - A Link to the Past"
    )
    assert datfiles.display_title("Addams Family, The") == "The Addams Family"
    assert datfiles.display_title("Mega Man") == "Mega Man"
    assert datfiles.sort_title("The Legend of Zelda") == "legend of zelda"
    assert datfiles.sort_title("Legend of Zelda, The") == "legend of zelda"
    assert datfiles.sort_title("Dr. Mario") == "dr mario"
    assert datfiles.buckets(["World"]) == {"na", "eu", "jp"}
    assert datfiles.buckets(["Japan", "USA"]) == {"na", "jp"}
    assert datfiles.buckets(["UK", "Australia"]) == {"eu"}
    assert datfiles.buckets(["Korea"]) == set()


def test_find_lists_takes_the_newest_and_skips_other_files(lists):
    found = datfiles.find_lists(lists)
    assert set(found) == {fl.NES, fl.GB, fl.PS1}
    assert found[fl.NES].version == "20240218-214640"
    assert found[fl.NES].source == "No-Intro"
    assert found[fl.PS1].source == "Redump"


def test_entries_are_read_with_checksums_and_serials(lists):
    found = datfiles.find_lists(lists)
    gb = list(datfiles.read_entries(found[fl.GB].path))
    assert gb[0].serial == "DMG-TRA" and gb[1].clone_of_id == "0001"
    assert gb[0].sha1 == fl.sha1("Tetris (World) (Rev 1)")  # lower case
    ps1 = list(datfiles.read_entries(found[fl.PS1].path))
    # The main file is the first track, not the cue sheet.
    assert ps1[0].sha1 == fl.sha1("Final Fantasy VII (USA) (Disc 1)")
    assert ps1[0].serial == "SCUS-94163"
    assert ps1[0].size == 700000100


# --- the loader -----------------------------------------------------------


def test_load_groups_games_and_versions(lists):
    row = load()
    assert row.ok, row.error
    assert row.stage == "Done"
    counts = json.loads(row.counts)
    assert counts == {
        "lists_found": 3,
        "consoles_with_games": 3,
        "games": 9,
        "unlicensed": 1,
        "versions": 15,
        "hidden": 0,
    }
    missing = row.problems.removeprefix("No list in the folder for: ").split(", ")
    assert "Super Nintendo Entertainment System" in missing
    assert "Nintendo Entertainment System" not in missing and "PlayStation" not in missing

    mega = game("mega-man")
    assert (mega.title, mega.title_na, mega.title_eu, mega.title_jp) == (
        "Mega Man",
        "Mega Man",
        "Mega Man",
        "Rockman",
    )
    assert (mega.in_na, mega.in_eu, mega.in_jp, mega.unlicensed) == (True, True, True, False)
    assert mega.regions == "USA,Europe,Japan"
    assert mega.source == "No-Intro"
    with SessionLocal() as db:
        names = list(db.scalars(select(GameVersion.name).where(GameVersion.game_id == mega.id)))
    # Best version first; the beta is left out.
    assert names == ["Mega Man (USA)", "Mega Man (Europe) (Rev 1)", "Rockman (Japan)"]

    zelda = game("the-legend-of-zelda")
    assert zelda.sort_title == "legend of zelda"
    assert zelda.title_jp == "Zelda no Densetsu - The Hyrule Fantasy"
    assert game("tetris").unlicensed is True
    assert game("1942").in_jp and game("1942").in_na and not game("1942").in_eu
    for gone in ("action-52", "star-keeper", "duck-hunt", "family-computer-disk-system"):
        assert game(gone) is None

    ff7 = game("final-fantasy-vii", "ps1")
    assert ff7.source == "Redump"
    with SessionLocal() as db:
        versions = list(db.scalars(select(GameVersion).where(GameVersion.game_id == ff7.id)))
    assert [(v.name, v.discs, v.serial) for v in versions] == [
        ("Final Fantasy VII (USA)", 3, "SCUS-94163"),
        ("Final Fantasy VII (Japan)", 3, "SCPS-10020"),
    ]
    # Redump lists group by title: a game renamed between regions stays two games.
    assert game("resident-evil", "ps1").title_jp is None
    assert game("biohazard", "ps1").title_jp == "Biohazard"
    assert game("interactive-cd-sampler-disc-volume-4", "ps1") is None


def test_reading_again_keeps_each_game_and_its_id(lists):
    load()
    before = {g: game(g).id for g in ("mega-man", "tetris", "1942")}
    load()
    assert {g: game(g).id for g in before} == before

    # A newer list makes the Japanese release the parent and drops 1942.
    newer = [
        ("0002", None, "Rockman (Japan)", None),
        ("0001", "0002", "Mega Man (USA)", None),
        ("0020", None, "Tetris (USA) (Unl)", None),
    ]
    fl.nointro(lists, fl.NES, "20250101-000000", newer)
    row = load()
    assert row.ok and json.loads(row.counts)["hidden"] == 3
    mega = game("mega-man")
    assert mega.id == before["mega-man"] and mega.listed is True
    assert mega.list_key.endswith(":0002")
    old = game("1942")
    assert old.id == before["1942"] and old.listed is False


def test_two_games_with_one_title_get_their_own_pages(lists):
    # A parent/clone list keeps them apart; a plain list would group them by title.
    newer = [
        ("0002", None, "Tetris (USA) (Unl)", None),
        ("0001", None, "Tetris (USA)", None),
        ("0003", "0001", "Tetris (Japan)", None),
        ("0004", None, "Tetris (Europe)", None),
        ("0005", None, "Tetris (Europe)", None),
    ]
    fl.nointro(lists, fl.NES, "20250101-000000", newer)
    load()
    # The best-known release gets the plain address; the others say what sets them apart.
    assert game("tetris").unlicensed is False and game("tetris").in_jp
    assert game("tetris-unl").unlicensed is True
    assert game("tetris-europe") is not None and game("tetris-2") is not None
    # Lists show a note that tells them apart; the best-known one needs none.
    assert game("tetris").variant is None
    assert game("tetris-unl").variant == "Unl"
    assert game("tetris-europe").variant == game("tetris-2").variant == "Europe"


def test_a_plain_list_groups_by_title(lists):
    fl.nointro(
        lists,
        fl.NES,
        "20250101-000000",
        [("0001", None, "Tetris (USA)", None), ("0002", None, "Tetris (Japan)", None)],
    )
    load()
    tetris = game("tetris")
    assert tetris.in_na and tetris.in_jp and game("tetris-2") is None


def test_load_without_a_lists_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "lists_dir", None)
    row = load()
    assert row.ok is False and row.error == games.NO_FOLDER
    monkeypatch.setattr(settings, "lists_dir", tmp_path / "nowhere")
    assert load().error == games.NO_FOLDER


def test_a_broken_list_is_noted_and_the_rest_still_load(lists, monkeypatch):
    real = datfiles.read_entries

    def flaky(path):
        if "Game Boy" in path.name:
            raise OSError("disk went away")
        return real(path)

    monkeypatch.setattr(datfiles, "read_entries", flaky)
    row = load()
    assert row.ok
    assert "Couldn't read Nintendo - Game Boy (20240217-014117).dat: OSError" in row.problems
    assert game("mega-man") is not None


def test_lists_are_read_again_when_they_change(lists, monkeypatch):
    assert runner.is_due("games") is True  # never read
    load()
    assert runner.is_due("games") is False
    path = lists / "Nintendo - Game Boy (20240217-014117).dat"
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert runner.is_due("games") is True
    monkeypatch.setattr(settings, "lists_dir", None)
    assert runner.is_due("games") is False


# --- the pages ------------------------------------------------------------


def test_console_game_list(admin_client, lists):
    load()
    r = admin_client.get("/api/consoles/nes/games")
    assert r.status_code == 200
    body = r.json()
    assert body["console"]["slug"] == "nes"
    assert body["total"] == 4
    assert [g["title"] for g in body["games"]] == [
        "1942",
        "The Legend of Zelda",
        "Mega Man",
        "Super Mario Bros.",
    ]
    assert body["games"][2] == {
        "slug": "mega-man",
        "title": "Mega Man",
        "variant": None,
        "regions": ["na", "eu", "jp"],
        "unlicensed": False,
        "versions": 3,
        "cover": None,
        "poster": None,
        "id": ANY,
        "mark": None,
        "form": None,
        "server": None,
        "owned": False,
        "wanted": False,
        "request": None,
        "play": None,
    }
    assert body["letters"] == {"#": 1, "L": 1, "M": 1, "S": 1}
    assert body["counts"] == {"all": 4, "na": 4, "eu": 2, "jp": 4, "unlicensed": 1}
    assert body["mine"] == {"all": 0, "na": 0, "eu": 0, "jp": 0}

    def titles(**params):
        return [
            g["title"] for g in admin_client.get("/api/consoles/nes/games", params=params).json()["games"]
        ]

    assert titles(region="eu") == ["Mega Man", "Super Mario Bros."]
    assert titles(region="jp") == ["1942", "The Legend of Zelda", "Mega Man", "Super Mario Bros."]
    assert titles(letter="#") == ["1942"]
    assert titles(letter="m") == ["Mega Man"]
    assert titles(q="rockman") == ["Mega Man"]
    assert titles(q="the legend") == ["The Legend of Zelda"]
    assert titles(q="100%_") == []
    assert titles(unlicensed="true") == [
        "1942",
        "The Legend of Zelda",
        "Mega Man",
        "Super Mario Bros.",
        "Tetris",
    ]
    assert titles(limit=2, offset=2) == ["Mega Man", "Super Mario Bros."]
    assert admin_client.get("/api/consoles/nes/games", params={"limit": 999}).status_code == 422
    assert admin_client.get("/api/consoles/nes/games", params={"region": "mars"}).status_code == 422
    assert admin_client.get("/api/consoles/atlantis/games").status_code == 404


def test_game_page(admin_client, lists):
    load()
    r = admin_client.get("/api/consoles/nes/games/mega-man")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Mega Man"
    assert body["console"] == {"slug": "nes", "name": "Nintendo Entertainment System", "short_name": "NES"}
    assert body["other_names"] == [{"region": "jp", "title": "Rockman"}]
    assert body["regions"] == ["na", "eu", "jp"]
    assert body["listed"] is True and body["source"] == "No-Intro"
    assert body["versions"][1] == {
        "name": "Mega Man (Europe) (Rev 1)",
        "title": "Mega Man",
        "regions": ["Europe"],
        "areas": ["eu"],
        "languages": [],
        "revision": "Rev 1",
        "serial": None,
        "size": 40976,
        "discs": 1,
        "unlicensed": False,
        "list": fl.NES,
    }
    gb = admin_client.get("/api/consoles/gb/games/tetris").json()
    assert gb["versions"][0]["serial"] == "DMG-TRA"
    assert gb["versions"][1]["languages"] == ["En"]
    assert admin_client.get("/api/consoles/nes/games/nope").status_code == 404
    assert admin_client.get("/api/consoles/atlantis/games/mega-man").status_code == 404


def test_console_pages_count_games(admin_client, lists):
    load()
    nes = admin_client.get("/api/consoles/nes").json()
    assert nes["games"] == {"all": 4, "na": 4, "eu": 2, "jp": 4, "unlicensed": 1}
    cards = {c["slug"]: c for c in admin_client.get("/api/consoles").json()["consoles"]}
    assert cards["nes"]["games"] == 4 and cards["ps1"]["games"] == 3 and cards["snes"]["games"] == 0


def test_games_need_sign_in(app, admin_client, lists):
    load()
    with client_for(app) as anon:
        assert anon.get("/api/consoles/nes/games").status_code == 401
        assert anon.get("/api/consoles/nes/games/mega-man").status_code == 401
    make_user(admin_client, must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/consoles/nes/games").status_code == 200


# --- the Settings page ----------------------------------------------------


def test_data_status_and_read_now(admin_client, lists):
    body = admin_client.get("/api/data/status").json()
    assert body["games"]["lists_dir_set"] is True
    assert body["games"]["last"] is None
    r = admin_client.post("/api/data/games/refresh")
    assert r.status_code == 202, r.text
    assert r.json()["run"]["ok"] is True
    body = admin_client.get("/api/data/status").json()
    assert body["games"]["last_ok"]["counts"]["games"] == 9
    assert body["totals"]["games"] == 9 and body["totals"]["versions"] == 15


def test_read_now_needs_the_folder(admin_client, monkeypatch):
    monkeypatch.setattr(settings, "lists_dir", None)
    assert admin_client.get("/api/data/status").json()["games"]["lists_dir_set"] is False
    r = admin_client.post("/api/data/games/refresh")
    assert r.status_code == 409 and r.json()["detail"] == games.NO_FOLDER


def test_a_game_known_only_from_a_bad_dump(tmp_path, monkeypatch):
    folder = tmp_path / "lists"
    fl.nointro(
        folder,
        fl.NES,
        "20240101-000000",
        [
            ("0001", None, "Mega Man (USA)", None),
            ("0002", "0001", "Mega Man (USA) [b]", None),
            ("0010", None, "Adibou (France) [b]", None),
            ("0011", "0010", "Adibou (France) (Alt) [b]", None),
            ("0020", None, "Action Replay (Europe) (Pirate) [b]", None),
            ("0030", None, "Beauty Salon (Europe) [b]", None),
            ("0031", "0030", "Salon Superstar (USA)", None),
        ],
    )
    monkeypatch.setattr(settings, "lists_dir", folder)
    assert load().ok
    # A bad dump beside a good one stays out.
    with SessionLocal() as db:
        names = set(db.scalars(select(GameVersion.name).where(GameVersion.game_id == game("mega-man").id)))
    assert names == {"Mega Man (USA)"}
    # A game with only bad dumps is still a game, with those versions.
    adibou = game("adibou")
    assert adibou is not None
    with SessionLocal() as db:
        names = set(db.scalars(select(GameVersion.name).where(GameVersion.game_id == adibou.id)))
    assert names == {"Adibou (France) [b]", "Adibou (France) (Alt) [b]"}
    # Something left out for another reason stays out.
    assert game("action-replay") is None
    # A release known only from a bad dump stays, beside the game's good ones;
    # the good one names the game.
    salon = game("salon-superstar")
    assert salon is not None and salon.title_eu == "Beauty Salon"
    with SessionLocal() as db:
        names = set(db.scalars(select(GameVersion.name).where(GameVersion.game_id == salon.id)))
    assert names == {"Salon Superstar (USA)", "Beauty Salon (Europe) [b]"}
