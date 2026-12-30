"""Settings > Backups: what a backup holds, restoring, uploads and the daily backup."""

import io
import json
import sqlite3
import zipfile
from datetime import timedelta

from sqlalchemy import select

from thevault import __version__, migrations, models
from thevault.db import SessionLocal
from thevault.services import backups, games, runner

from .conftest import client_for, make_user, sign_in


def add_catalog() -> int:
    """A console, a game with a version, IGDB details and the lists' marker."""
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
        game = models.Game(
            console_id=nes.id,
            list_key="tetris",
            slug="tetris",
            title="Tetris",
            sort_title="tetris",
            regions="USA",
            source="nointro",
        )
        db.add(game)
        db.flush()
        db.add(
            models.GameVersion(
                game_id=game.id, name="Tetris (USA)", title="Tetris", regions="USA", list_name="NES"
            )
        )
        db.add(models.IgdbGame(id=1, name="Tetris", data="{}"))
        db.flush()
        db.add(models.IgdbMatch(game_id=game.id, console_id=nes.id, igdb_id=1, how="exact"))
        db.add(models.Setting(key=games.SEEN_KEY, value="lists-v1"))
        db.commit()
        return game.id


def db_in(zip_bytes: bytes, tmp_path) -> sqlite3.Connection:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        (tmp_path / "out.db").write_bytes(zf.read("vault.db"))
    return sqlite3.connect(tmp_path / "out.db")


def count(con: sqlite3.Connection, table: str) -> int:
    return con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_a_backup_keeps_people_and_settings_and_leaves_out_what_readings_bring_back(admin_client, tmp_path):
    game_id = add_catalog()
    assert admin_client.put("/api/consoles/nes/games/tetris/mark", json={"mark": "own"}).status_code == 200
    made = admin_client.post("/api/backups")
    assert made.status_code == 201
    b = made.json()
    assert b["kind"] == "manual" and b["version"] == __version__ and b["schema"] == migrations.LATEST
    assert b["counts"] == {"profiles": 1, "marks": 1, "plays": 0, "games": 1} and b["size"] > 0

    listed = admin_client.get("/api/backups").json()
    assert [x["name"] for x in listed["backups"]] == [b["name"]]
    assert listed["daily"] is True and listed["keep"] == 7
    assert "keep them private" in listed["warning"]

    download = admin_client.get(f"/api/backups/{b['name']}")
    assert download.status_code == 200 and download.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(download.content)) as zf:
        manifest = json.loads(zf.read("backup.json"))
    assert manifest["app"] == "The Vault" and manifest["kind"] == "manual"
    con = db_in(download.content, tmp_path)
    assert count(con, "users") == 1 and count(con, "marks") == 1 and count(con, "games") == 1
    assert con.execute("SELECT id FROM games").fetchone() == (game_id,)
    assert con.execute("SELECT value FROM settings WHERE key = ?", (games.SEEN_KEY,)).fetchone() == (
        "lists-v1",
    )
    for table in backups.LEAVE_OUT:
        assert count(con, table) == 0, table
    con.close()


def test_restoring_puts_everything_back_after_a_backup_of_now(admin_client):
    add_catalog()
    admin_client.put("/api/settings", json={"first_region": "jp"})
    first = admin_client.post("/api/backups").json()

    make_user(admin_client, "kid")
    admin_client.put("/api/settings", json={"first_region": "eu"})
    assert admin_client.put("/api/consoles/nes/games/tetris/mark", json={"mark": "want"}).status_code == 200

    assert admin_client.post(f"/api/backups/{first['name']}/restore", json={}).status_code == 400
    r = admin_client.post(f"/api/backups/{first['name']}/restore", json={"confirm": True})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["restored"]["name"] == first["name"]
    assert done["backup_first"]["kind"] == "before-restore"

    # The same session goes on: the sign-in secret and the profile came back.
    assert admin_client.get("/api/settings").json()["first_region"] == "jp"
    assert [u["username"] for u in admin_client.get("/api/users").json()] == ["Boss"]
    with SessionLocal() as db:
        assert db.scalars(select(models.Mark)).all() == []
        # The lists are read again, for the versions the backup left out.
        assert db.get(models.Setting, games.SEEN_KEY) is None
        assert db.scalar(select(models.Game.title)) == "Tetris"
    kinds = [b["kind"] for b in admin_client.get("/api/backups").json()["backups"]]
    assert sorted(kinds) == ["before-restore", "manual"]


def test_restoring_doesnt_bring_back_a_sign_in_ended_since(app, admin_client):
    from .conftest import sign_in

    make_user(admin_client, "kid", must_change_password=False)
    lost = sign_in(app, "kid", "first password 1")
    kept = sign_in(app, "kid", "first password 1")
    b = admin_client.post("/api/backups").json()
    # The lost phone is signed out after the backup was made.
    mine = [x for x in kept.get("/api/auth/sign-ins").json()["sign_ins"] if not x["current"]][0]
    assert kept.delete(f"/api/auth/sign-ins/{mine['id']}").status_code == 204
    assert lost.get("/api/me/games").status_code == 401
    assert admin_client.post(f"/api/backups/{b['name']}/restore", json={"confirm": True}).status_code == 200
    assert lost.get("/api/me/games").status_code == 401
    assert kept.get("/api/me/games").status_code == 200
    assert admin_client.get("/api/settings").status_code == 200


def test_restoring_waits_for_a_reading_to_finish(admin_client, monkeypatch):
    b = admin_client.post("/api/backups").json()

    class Running:
        def is_alive(self):
            return True

    monkeypatch.setitem(runner._running, "igdb", Running())
    r = admin_client.post(f"/api/backups/{b['name']}/restore", json={"confirm": True})
    assert r.status_code == 409 and "reading is running" in r.json()["detail"]


def test_uploads_are_checked_before_they_are_kept(admin_client, tmp_path):
    good = admin_client.get(f"/api/backups/{admin_client.post('/api/backups').json()['name']}").content
    for junk in (b"not a zip", b"", zip_with(tmp_path, {"readme.txt": b"hi"})):
        r = admin_client.post(
            "/api/backups/upload", content=junk, headers={"Content-Type": "application/zip"}
        )
        assert r.status_code == 400, junk[:20]
    r = admin_client.post("/api/backups/upload", content=good, headers={"Content-Type": "application/zip"})
    assert r.status_code == 201 and r.json()["kind"] == "uploaded"
    restored = admin_client.post(f"/api/backups/{r.json()['name']}/restore", json={"confirm": True})
    assert restored.status_code == 200


def zip_with(tmp_path, files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return out.getvalue()


def test_a_backup_from_a_newer_version_or_without_an_admin_is_refused(admin_client, tmp_path):
    good = admin_client.get(f"/api/backups/{admin_client.post('/api/backups').json()['name']}").content
    con = db_in(good, tmp_path)
    con.execute(f"PRAGMA user_version = {migrations.LATEST + 1}")
    con.commit()
    con.close()
    manifest = json.dumps({"app": "The Vault", "version": "9.9.9"})
    newer = zip_with(tmp_path, {"backup.json": manifest, "vault.db": (tmp_path / "out.db").read_bytes()})
    r = admin_client.post("/api/backups/upload", content=newer)
    assert r.status_code == 400 and "newer version" in r.json()["detail"]

    con = db_in(good, tmp_path)
    con.execute("UPDATE users SET role = 'user'")
    con.commit()
    con.close()
    no_admin = zip_with(tmp_path, {"backup.json": manifest, "vault.db": (tmp_path / "out.db").read_bytes()})
    r = admin_client.post("/api/backups/upload", content=no_admin)
    assert r.status_code == 400 and "no admin" in r.json()["detail"]


def test_only_admins_see_backups_and_names_stay_in_the_folder(app, admin_client):
    b = admin_client.post("/api/backups").json()
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/backups").status_code == 403
    assert kid.get(f"/api/backups/{b['name']}").status_code == 403
    assert client_for(app).get("/api/backups").status_code == 401
    assert admin_client.get("/api/backups/..%2Fvault.db").status_code == 404
    assert admin_client.get("/api/backups/vault.db").status_code == 404
    # A real backup downloads as itself.
    got = admin_client.get(f"/api/backups/{b['name']}")
    assert got.status_code == 200 and got.content[:2] == b"PK"
    assert b["name"] in got.headers["content-disposition"]
    # A name in the right form that isn't in the folder, and one that's a folder, aren't found.
    unknown = b["name"].replace("-manual", "-scheduled")
    assert admin_client.get(f"/api/backups/{unknown}").status_code == 404
    assert admin_client.delete(f"/api/backups/{unknown}").status_code == 404
    r = admin_client.post(f"/api/backups/{unknown}/restore", json={"confirm": True})
    assert (r.status_code, r.json()["detail"]) == (400, "No such backup.")
    stray = backups.folder() / unknown
    stray.mkdir()
    try:
        assert backups.NAME.match(stray.name) and backups.path_of(stray.name) is None
        assert admin_client.get(f"/api/backups/{stray.name}").status_code == 404
    finally:
        stray.rmdir()
    assert admin_client.delete(f"/api/backups/{b['name']}").status_code == 204
    assert admin_client.delete(f"/api/backups/{b['name']}").status_code == 404
    assert admin_client.get(f"/api/backups/{b['name']}").status_code == 404


def test_the_daily_backup_keeps_the_newest_few(admin_client, monkeypatch):
    admin_client.put("/api/settings", json={"backup_keep": 2})
    assert backups.run_daily_if_due()["kind"] == "scheduled"
    assert backups.run_daily_if_due() is None  # not due again yet
    for _ in range(2):
        backups.make("scheduled")
    backups.make("manual")
    backups.prune(backups.keep())
    left = backups.list_all()
    assert [b["kind"] for b in left].count("scheduled") == 2 and [b["kind"] for b in left].count(
        "manual"
    ) == 1

    # Due once the last daily one is a day old; never while they're off.
    later = backups.utcnow() + timedelta(days=1)
    monkeypatch.setattr(backups, "utcnow", lambda: later)
    admin_client.put("/api/settings", json={"backup_daily": "off"})
    assert backups.run_daily_if_due() is None
    admin_client.put("/api/settings", json={"backup_daily": "on"})
    assert backups.run_daily_if_due() is not None


def test_a_failed_daily_backup_shows_until_one_works(admin_client, monkeypatch):
    def broken(kind):
        raise OSError("disk full")

    monkeypatch.setattr(backups, "make", broken)
    assert backups.run_daily_if_due() is None
    assert backups.problem()["error"] == "disk full"
    assert admin_client.get("/api/backups").json()["problem"]["error"] == "disk full"
    monkeypatch.undo()
    assert backups.run_daily_if_due() is not None
    assert backups.problem() is None


def test_the_next_daily_backup_is_the_hourly_check_that_makes_it(admin_client, monkeypatch):
    soon = models.utcnow() + timedelta(minutes=40)
    monkeypatch.setattr(runner, "next_check", lambda: soon)
    assert admin_client.get("/api/backups").json()["next_daily"] == soon.isoformat()
    assert admin_client.get("/api/system/overview").json()["next_daily_backup"] == soon.isoformat()
    # Due already, and no hourly check running (tests): it says now.
    monkeypatch.setattr(runner, "next_check", lambda: None)
    shown = admin_client.get("/api/backups").json()["next_daily"]
    assert shown < soon.isoformat()


def test_restoring_an_older_backup_upgrades_it_without_a_second_backup(admin_client, tmp_path):
    first = admin_client.post("/api/backups").json()
    # Make the backup's database one schema older, as an older version would have.
    path = backups.path_of(first["name"])
    with zipfile.ZipFile(path) as zf:
        manifest = zf.read("backup.json")
        (tmp_path / "vault.db").write_bytes(zf.read("vault.db"))
    con = sqlite3.connect(tmp_path / "vault.db")
    con.execute(f"PRAGMA user_version = {migrations.LATEST - 1}")
    con.commit()
    con.close()
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("backup.json", manifest)
        zf.write(tmp_path / "vault.db", "vault.db")

    r = admin_client.post(f"/api/backups/{first['name']}/restore", json={"confirm": True})
    assert r.status_code == 200, r.text
    assert migrations.version_of(SessionLocal().get_bind().url.database) == migrations.LATEST
    kinds = sorted(b["kind"] for b in admin_client.get("/api/backups").json()["backups"])
    assert kinds == ["before-restore", "manual"]
