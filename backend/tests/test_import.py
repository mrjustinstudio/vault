"""Bringing a person's games over in a CSV file, and taking them away again.
The rules: a preview first, nothing added without a yes and only to the
person's own list, a backup first, and no doubles."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import timedelta

from thevault import models
from thevault.db import SessionLocal
from thevault.services import backups, importing, requesting

from .conftest import client_for, make_user, sign_in

CONSOLES = (
    ("nes", "Nintendo Entertainment System", "NES", "Nintendo"),
    ("snes", "Super Nintendo Entertainment System", "SNES", "Nintendo"),
    ("md", "Mega Drive / Genesis", "Genesis", "Sega"),
    ("ps1", "PlayStation", "PS1", "Sony"),
    ("gb", "Game Boy", "GB", "Nintendo"),
)
GAMES = (
    ("nes", "smb", "Super Mario Bros.", None),
    ("nes", "deadly", "=Deadly Towers", None),
    ("snes", "zelda", "Legend of Zelda, The - A Link to the Past", None),
    ("md", "sonic", "Sonic the Hedgehog", None),
    ("ps1", "ff7", "Final Fantasy VII", None),
    ("gb", "tetris", "Tetris", None),
    # The same name twice: the person chooses, or the variant column does.
    ("gb", "pinball", "Pinball", "Rev 1"),
    ("gb", "pinball-2", "Pinball", "Rev 2"),
)


def add_games() -> dict[str, int]:
    ids = {}
    with SessionLocal() as db:
        consoles = {}
        for slug, name, short, maker in CONSOLES:
            c = models.Console(
                slug=slug, name=name, short_name=short, kind="home", generation=3, maker_name=maker
            )
            db.add(c)
            db.flush()
            consoles[slug] = c.id
        for console, slug, title, variant in GAMES:
            g = models.Game(
                console_id=consoles[console],
                list_key=slug,
                slug=slug,
                title=title,
                variant=variant,
                sort_title=title.lower(),
                regions="USA",
                in_na=True,
                source="nointro",
            )
            db.add(g)
            db.flush()
            ids[slug] = g.id
        db.commit()
    return ids


def preview(c, text: str):
    return c.post(
        "/api/me/import/preview", content=text.encode("utf-8"), headers={"Content-Type": "text/csv"}
    )


def save(c, rows: list[dict], choose: dict[int, int] | None = None):
    """Save every matched row, and chosen ones for rows that fit several."""
    items = []
    for r in rows:
        if r["state"] == "matched" or (r["state"] == "choose" and choose and r["line"] in choose):
            gid = r["games"][0] if r["state"] == "matched" else choose[r["line"]]
            items.append(
                {
                    "game_id": gid,
                    "mark": r["mark"],
                    "form": r["form"],
                    "play": r["play"],
                    "started_on": r["started_on"],
                    "finished_on": r["finished_on"],
                    "rating": r["rating"],
                }
            )
    return c.post("/api/me/import/save", json={"items": items})


def forms(user_name: str) -> dict:
    """Each owned game's shelf or file, by slug."""
    with SessionLocal() as db:
        u = db.query(models.User).filter_by(username=user_name).one()
        return {
            db.get(models.Game, m.game_id).slug: m.form
            for m in db.query(models.Mark).filter_by(user_id=u.id, status="own")
        }


def mine(user_name: str) -> dict:
    with SessionLocal() as db:
        u = db.query(models.User).filter_by(username=user_name).one()
        marks = {
            db.get(models.Game, m.game_id).slug: m.status
            for m in db.query(models.Mark).filter_by(user_id=u.id)
        }
        plays = {
            db.get(models.Game, p.game_id).slug: p.status
            for p in db.query(models.Play).filter_by(user_id=u.id)
        }
    return {"marks": marks, "plays": plays}


def test_the_example_file_matches_and_saves_on_my_profile(admin_client, monkeypatch):
    add_games()
    monkeypatch.setattr(
        requesting, "ask", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked Requestarr"))
    )
    r = admin_client.get("/api/me/import/example.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert r.text.startswith(
        "\ufeffplatform,name,variant,mark,play_status,started_on,finished_on,form,rating\r\n"
    )

    p = preview(admin_client, r.text)
    assert p.status_code == 200
    body = p.json()
    assert body["counts"] == {"matched": 5, "choose": 0, "not_found": 0, "skipped": 0}
    # Nothing is saved by a preview.
    assert mine("Boss") == {"marks": {}, "plays": {}}
    assert body["games"][str(body["rows"][0]["games"][0])]["title"] == "Super Mario Bros."

    s = save(admin_client, body["rows"])
    assert s.status_code == 200
    assert s.json()["saved"] == 5
    assert s.json()["backup"].endswith("-before-import.zip")
    assert mine("Boss") == {
        "marks": {"smb": "own", "zelda": "own", "sonic": "own", "ff7": "want"},
        "plays": {"smb": "finished", "zelda": "playing", "tetris": "finished"},
    }
    # The file says how for two of them; the third doesn't say.
    assert forms("Boss") == {"smb": "shelf", "zelda": None, "sonic": "file"}
    with SessionLocal() as db:
        smb = db.query(models.Play).join(models.Game).filter(models.Game.slug == "smb").one()
        assert smb.finished_on.isoformat() == "1999-12-25"
        event = db.query(models.Event).filter_by(action="account.import").one()
        assert (event.who, event.target) == ("Boss", "5")
    kinds = admin_client.get("/api/backups").json()
    assert kinds["kinds"]["before-import"] == "Before an import"
    assert [b["kind"] for b in kinds["backups"]] == ["before-import"]


def test_a_list_from_another_app_is_owned_games(admin_client):
    add_games()
    text = (
        "Name;Platforms;CompletionStatus;Favorite\n"
        "Final Fantasy VII;Sony PlayStation;Beaten;True\n"
        "Sonic the Hedgehog;Sega Genesis;Abandoned;False\n"
        "Tetris (World) (Rev 1);Nintendo Game Boy;Plan to Play;False\n"
        "The Legend of Zelda: A Link to the Past;Super Famicom, Super Nintendo;;False\n"
        "Halo;PC (Windows);Playing;False\n"
        "Nope;Nintendo Entertainment System;Not Played;False\n"
        "Super Mario Bros.;NES;Some status I made up;False\n"
    )
    rows = preview(admin_client, text).json()["rows"]
    # Another app's list is the game files the person has.
    assert {r["form"] for r in rows} == {"file"}
    states = [(r["name"], r["state"], r["reason"], r["mark"], r["play"]) for r in rows]
    assert states == [
        ("Final Fantasy VII", "matched", None, "own", "finished"),
        ("Sonic the Hedgehog", "matched", None, "own", "dropped"),
        ("Tetris (World) (Rev 1)", "matched", None, "own", "backlog"),
        ("The Legend of Zelda: A Link to the Past", "matched", None, "own", None),
        ("Halo", "not_found", "platform", "own", "playing"),
        ("Nope", "not_found", "name", "own", "backlog"),
        # An unknown status still brings the game, and says why its status didn't come.
        ("Super Mario Bros.", "matched", "play", "own", None),
    ]


def test_on_hold_and_incomplete_come_with_no_play_status_and_played_is_played(admin_client):
    # Backlog would say these are still to be played; none of ours fits, so none is set.
    # Played is one of ours.
    add_games()
    text = (
        "Name;Platforms;CompletionStatus\n"
        "Final Fantasy VII;Sony PlayStation;Played\n"
        "Sonic the Hedgehog;Sega Genesis;On Hold\n"
        "Super Mario Bros.;NES;incomplete\n"
    )
    rows = preview(admin_client, text).json()["rows"]
    got = [(r["name"], r["state"], r["reason"], r["mark"], r["play"], r["said"]) for r in rows]
    assert got == [
        ("Final Fantasy VII", "matched", None, "own", "played", None),
        ("Sonic the Hedgehog", "matched", "no_status", "own", None, "On Hold"),
        ("Super Mario Bros.", "matched", "no_status", "own", None, "incomplete"),
    ]
    assert save(admin_client, rows).json()["saved"] == 3
    assert mine("Boss") == {"marks": {"ff7": "own", "sonic": "own", "smb": "own"}, "plays": {"ff7": "played"}}
    # With an empty mark there's nothing left to add, so the row is left out.
    left = preview(admin_client, "platform,name,mark,play_status\nNES,Super Mario Bros.,,On Hold\n").json()
    assert (left["rows"][0]["state"], left["rows"][0]["reason"]) == ("skipped", "nothing")


def test_rows_that_fit_several_games_are_for_me_to_choose(admin_client, monkeypatch):
    ids = add_games()
    rows = preview(admin_client, "platform,name,variant\nGame Boy,Pinball,\nGame Boy,Pinball,Rev 2\n").json()[
        "rows"
    ]
    assert rows[0]["state"] == "choose"
    assert sorted(rows[0]["games"]) == sorted([ids["pinball"], ids["pinball-2"]])
    assert rows[1]["state"] == "matched" and rows[1]["games"] == [ids["pinball-2"]]
    # Unchosen ones aren't saved; the chosen one is.
    assert save(admin_client, rows, choose={rows[0]["line"]: ids["pinball"]}).json()["saved"] == 2
    assert mine("Boss")["marks"] == {"pinball": "own", "pinball-2": "own"}


def test_importing_twice_makes_no_doubles_and_keeps_what_i_set(admin_client):
    add_games()
    admin_client.put("/api/consoles/nes/games/smb/mark", json={"mark": "want"})
    admin_client.put("/api/consoles/ps1/games/ff7/mark", json={"mark": "own"})
    admin_client.put(
        "/api/consoles/gb/games/tetris/play",
        json={"status": "dropped", "started_on": None, "finished_on": None},
    )
    text = (
        "platform,name,mark,play_status\n"
        "NES,Super Mario Bros.,own,\n"  # want -> own: they got it
        "PS1,Final Fantasy VII,want,\n"  # own stays own
        "GB,Tetris,,finished\n"  # their own status stays
        "Genesis,Sonic the Hedgehog,own,playing\n"
        "Genesis,Sonic the Hedgehog,want,\n"  # the same game twice in one file
    )
    rows = preview(admin_client, text).json()["rows"]
    first = save(admin_client, rows).json()
    assert (first["saved"], first["same"], first["kept"]) == (2, 0, 2)
    assert mine("Boss") == {
        "marks": {"smb": "own", "ff7": "own", "sonic": "own"},
        "plays": {"tetris": "dropped", "sonic": "playing"},
    }
    again = save(admin_client, preview(admin_client, text).json()["rows"]).json()
    assert (again["saved"], again["same"], again["kept"]) == (0, 2, 2)
    with SessionLocal() as db:
        assert db.query(models.Mark).count() == 3


def test_my_list_exports_as_csv_and_reads_back(admin_client):
    add_games()
    admin_client.put("/api/consoles/nes/games/deadly/mark", json={"mark": "own", "form": "shelf"})
    admin_client.put("/api/consoles/gb/games/pinball-2/mark", json={"mark": "want"})
    admin_client.put(
        "/api/consoles/gb/games/tetris/play",
        json={"status": "finished", "started_on": "2020-01-02", "finished_on": "2020-02-03"},
    )
    r = admin_client.get("/api/me/export.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text.lstrip("\ufeff"))))
    assert rows[0] == list(importing.COLUMNS)
    # A name that starts like a formula is written so a spreadsheet won't run it.
    assert ["Nintendo Entertainment System", "'=Deadly Towers", "", "own", "", "", "", "shelf", ""] in rows
    assert ["Game Boy", "Tetris", "", "", "finished", "2020-01-02", "2020-02-03", "", ""] in rows
    assert ["Game Boy", "Pinball", "Rev 2", "want", "", "", "", "", ""] in rows

    back = preview(admin_client, r.text).json()
    assert back["counts"]["matched"] == 3
    assert {r["name"] for r in back["rows"]} == {"=Deadly Towers", "Tetris", "Pinball"}
    done = save(admin_client, back["rows"]).json()
    assert (done["saved"], done["same"], done["kept"]) == (0, 3, 0)
    assert forms("Boss") == {"deadly": "shelf"}


def test_a_list_without_a_mark_column_can_still_say_shelf(admin_client):
    add_games()
    text = "name,platform,format\nSuper Mario Bros.,NES,cartridge\nTetris,Game Boy,\n"
    rows = preview(admin_client, text).json()["rows"]
    # Its own column wins; an empty cell is a file, as for any other app's list.
    assert [(r["mark"], r["form"]) for r in rows] == [("own", "shelf"), ("own", "file")]


def test_shelf_or_file_comes_in_where_mine_doesnt_say(admin_client):
    add_games()
    admin_client.put("/api/consoles/nes/games/deadly/mark", json={"mark": "own"})
    admin_client.put("/api/consoles/snes/games/zelda/mark", json={"mark": "own", "form": "file"})
    text = (
        "platform,name,mark,form\n"
        "NES,=Deadly Towers,own,cartridge\n"
        'SNES,"Legend of Zelda, The - A Link to the Past",own,shelf\n'
        "NES,Super Mario Bros.,own,something else\n"
        "PlayStation,Final Fantasy VII,want,shelf\n"
    )
    rows = preview(admin_client, text).json()["rows"]
    assert [(r["state"], r["form"]) for r in rows] == [
        ("matched", "shelf"),
        ("matched", "shelf"),
        # A word it doesn't know says nothing; a want has no shelf.
        ("matched", None),
        ("matched", None),
    ]
    done = save(admin_client, rows).json()
    # Deadly Towers gets the shelf it didn't say; Zelda keeps the person's own "file".
    assert (done["saved"], done["kept"]) == (3, 1)
    assert forms("Boss") == {"deadly": "shelf", "zelda": "file", "smb": None}


def test_files_it_cant_read_say_why(admin_client, monkeypatch):
    add_games()
    assert (
        admin_client.post("/api/me/import/preview", content=b"").json()["detail"]
        == "Choose a CSV file first."
    )
    r = preview(admin_client, "title,year\nTetris,1989\n")
    assert r.status_code == 400
    assert (
        r.json()["detail"]
        == "The file needs a column for the game's name and one for its platform. See the example file."
    )
    monkeypatch.setattr(importing, "MAX_BYTES", 10)
    assert preview(admin_client, "platform,name\nGame Boy,Tetris\n").status_code == 413
    monkeypatch.setattr(importing, "MAX_BYTES", 8 * 1024 * 1024)
    # Old spreadsheet files saved as Windows text still read.
    r = admin_client.post(
        "/api/me/import/preview", content="platform,name\nGame Boy,Pokémon\n".encode("cp1252")
    )
    assert r.status_code == 200 and r.json()["rows"][0]["name"] == "Pokémon"
    assert admin_client.post("/api/me/import/save", json={"items": []}).status_code == 400
    assert (
        admin_client.post(
            "/api/me/import/save", json={"items": [{"game_id": 1, "mark": "borrowed"}]}
        ).status_code
        == 422
    )


def test_it_says_why_in_my_language(admin_client):
    r = admin_client.post(
        "/api/me/import/preview", content=b"title\nTetris\n", headers={"Accept-Language": "de"}
    )
    assert r.status_code == 400
    assert r.json()["detail"] == (
        "Die Datei braucht eine Spalte für den Namen des Spiels und eine für seine Plattform. "
        "Sieh dir die Beispieldatei an."
    )


def test_nothing_is_saved_without_a_backup(admin_client, monkeypatch):
    ids = add_games()

    def no_room(*a, **k):
        raise OSError("No space left on device")

    monkeypatch.setattr(backups, "make", no_room)
    r = admin_client.post("/api/me/import/save", json={"items": [{"game_id": ids["smb"], "mark": "own"}]})
    assert r.status_code == 503
    assert mine("Boss")["marks"] == {}


def test_only_the_last_few_before_import_backups_are_kept_for_each_person(app, admin_client, monkeypatch):
    ids = add_games()
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    one = {"items": [{"game_id": ids["smb"], "mark": "own"}]}
    assert kid.post("/api/me/import/save", json=one).status_code == 200

    def before_import():
        return [b for b in admin_client.get("/api/backups").json()["backups"] if b["kind"] == "before-import"]

    # Saved again within a few minutes: the backup from just before is used again.
    first = admin_client.post("/api/me/import/save", json=one).json()["backup"]
    assert admin_client.post("/api/me/import/save", json=one).json()["backup"] == first
    assert len(before_import()) == 2
    monkeypatch.setattr(backups, "REUSE_BEFORE_IMPORT", timedelta(0))
    for _ in range(backups.KEEP_BEFORE_IMPORT + 2):
        admin_client.post("/api/me/import/save", json=one)
    # The admin's newest few, and the kid's own one is still there.
    kept = before_import()
    assert len(kept) == backups.KEEP_BEFORE_IMPORT + 1
    assert sum(1 for b in kept if b.get("by") != kept[0]["by"]) == 1


def test_each_person_imports_onto_their_own_profile(admin_client, app):
    ids = add_games()
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert (
        kid.post(
            "/api/me/import/save", json={"items": [{"game_id": ids["tetris"], "mark": "own"}]}
        ).status_code
        == 200
    )
    assert mine("kid")["marks"] == {"tetris": "own"}
    assert mine("Boss")["marks"] == {}
    assert "Tetris" in kid.get("/api/me/export.csv").text
    assert "Tetris" not in admin_client.get("/api/me/export.csv").text
    stranger = client_for(app)
    assert stranger.get("/api/me/export.csv").status_code == 401
    assert stranger.get("/api/me/import/example.csv").status_code == 401
    assert preview(stranger, "platform,name\nGB,Tetris\n").status_code == 401


def test_a_long_list_is_read_in_pieces(admin_client, monkeypatch):
    add_games()
    # Pieces of two ids stand in for SQLite's limit on one IN (...).
    monkeypatch.setattr(importing, "CHUNK", 2)
    text = admin_client.get("/api/me/import/example.csv").text
    body = preview(admin_client, text).json()
    assert body["counts"]["matched"] == 5 and len(body["games"]) == 5
    assert save(admin_client, body["rows"]).json()["saved"] == 5


def test_owning_a_wanted_game_takes_back_its_request(admin_client, monkeypatch):
    ids = add_games()
    taken_back = []
    monkeypatch.setattr(requesting, "cancel_id", lambda user, request_id: taken_back.append(request_id))
    with SessionLocal() as db:
        boss = db.query(models.User).filter_by(username="Boss").one()
        db.add(
            models.Mark(
                user_id=boss.id, game_id=ids["smb"], status="want", request_id=41, request_status="pending"
            )
        )
        db.commit()
    admin_client.post("/api/me/import/save", json={"items": [{"game_id": ids["smb"], "mark": "own"}]})
    assert taken_back == [41]
    with SessionLocal() as db:
        m = db.query(models.Mark).one()
        assert (m.status, m.request_id, m.request_status, m.request_note) == ("own", None, None, None)


def test_days_the_play_buttons_wouldnt_take_are_left_out(admin_client):
    add_games()
    rows = preview(
        admin_client,
        "platform,name,play_status,started_on,finished_on\nGB,Tetris,finished,1900-01-01,2999-01-01\n",
    ).json()["rows"]
    save(admin_client, rows)
    with SessionLocal() as db:
        p = db.query(models.Play).one()
        assert (p.status, p.started_on, p.finished_on) == ("finished", None, None)


def test_no_import_while_a_restore_runs(admin_client):
    ids = add_games()
    assert backups.RESTORE_LOCK.acquire(blocking=False)
    try:
        r = admin_client.post("/api/me/import/save", json={"items": [{"game_id": ids["smb"], "mark": "own"}]})
    finally:
        backups.RESTORE_LOCK.release()
    assert r.status_code == 409
    assert r.json()["detail"] == "A restore is running. Try again when it has finished."
    assert mine("Boss")["marks"] == {}


def ratings(user_name: str) -> dict:
    with SessionLocal() as db:
        u = db.query(models.User).filter_by(username=user_name).one()
        return {
            db.get(models.Game, p.game_id).slug: p.rating
            for p in db.query(models.Play).filter_by(user_id=u.id)
            if p.rating is not None
        }


def test_ratings_come_in_out_of_100_or_as_stars_and_fill_only_empty_ones(admin_client):
    add_games()
    text = (
        "Name,Platform,CompletionStatus,UserScore\n"
        "Super Mario Bros.,NES,Beaten,85\n"
        "Sonic the Hedgehog,Sega Genesis,,4/5\n"
        "Final Fantasy VII,Sony PlayStation,On Hold,8.5/10\n"
        "Tetris,Game Boy,Playing,90%\n"
        "Legend of Zelda: A Link to the Past,SNES,,a lot\n"
        "Pinball,Game Boy,,101\n"
    )
    rows = preview(admin_client, text).json()["rows"]
    got = [(r["name"], r["play"], r["rating"], r["reason"], r["said"]) for r in rows]
    assert got == [
        ("Super Mario Bros.", "finished", 85, None, None),
        # A rating alone says the game was played.
        ("Sonic the Hedgehog", "played", 80, None, None),
        ("Final Fantasy VII", "played", 85, None, None),
        ("Tetris", "playing", 90, None, None),
        # A rating that can't be read says nothing: the game still comes.
        ("Legend of Zelda: A Link to the Past", None, None, None, None),
        ("Pinball", None, None, None, None),
    ]
    # The person rated Tetris already: theirs stays. Sonic had a status but no rating: the file fills it.
    admin_client.put("/api/consoles/gb/games/tetris/rating", json={"rating": 40})
    admin_client.put(
        "/api/consoles/md/games/sonic/play",
        json={"status": "backlog", "started_on": None, "finished_on": None},
    )
    s = save(admin_client, rows).json()
    # Every matched game also got an own mark, so each counts as saved.
    assert (s["saved"], s["kept"]) == (5, 0)
    assert ratings("Boss") == {"smb": 85, "sonic": 80, "ff7": 85, "tetris": 40}
    assert mine("Boss")["plays"] == {
        "smb": "finished",
        "sonic": "backlog",
        "ff7": "played",
        "tetris": "played",
    }
    # And they go out again in The Vault's own list.
    out = list(csv.reader(io.StringIO(admin_client.get("/api/me/export.csv").text.lstrip("\ufeff"))))
    assert ["Game Boy", "Tetris", "", "own", "played", "", "", "file", "40"] in out
    # A rating alone, sent straight to the save, still comes as Played.
    smb = rows[0]["games"][0]
    admin_client.put(
        "/api/consoles/nes/games/smb/play", json={"status": None, "started_on": None, "finished_on": None}
    )
    admin_client.put("/api/consoles/nes/games/smb/rating", json={"rating": None})
    admin_client.put(
        "/api/consoles/nes/games/smb/play", json={"status": None, "started_on": None, "finished_on": None}
    )
    r = admin_client.post("/api/me/import/save", json={"items": [{"game_id": smb, "rating": 70}]})
    assert r.json()["saved"] == 1
    assert ratings("Boss")["smb"] == 70 and mine("Boss")["plays"]["smb"] == "played"
    bad = admin_client.post("/api/me/import/save", json={"items": [{"game_id": smb, "rating": 170}]})
    assert bad.status_code == 422


def test_a_zip_listing_too_many_files_is_turned_down_before_it_is_opened(admin_client, monkeypatch):
    """Part C: Python reads a zip's whole list of files when it opens one."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for i in range(30):
            zf.writestr(f"x/{i}.txt", b"")
    monkeypatch.setattr(importing, "MAX_ZIP_ENTRIES", 20)
    opened = []
    monkeypatch.setattr(zipfile, "ZipFile", lambda *a, **k: opened.append(1))
    r = admin_client.post("/api/me/import/preview", content=out.getvalue())
    assert r.status_code == 400 and "too many files" in r.json()["detail"]
    assert opened == []


def test_a_name_made_of_brackets_is_quick():
    import time

    names = importing.Names([])
    started = time.perf_counter()
    for name in ("(" * 400, "(a)" * 160, " " * 400 + "x", "(a)" * 100_000):
        assert names.find(name) == set()
    assert time.perf_counter() - started < 1
    bare = "Tetris (USA) [!]  "
    while importing._TAGS.search(bare):
        bare = importing._TAGS.sub("", bare).rstrip()
    assert bare == "Tetris"
