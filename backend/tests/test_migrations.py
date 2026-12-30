"""Schema migrations: a new database and an upgraded one match models.py,
and a database The Vault 0.9.0 made upgrades with everything kept."""

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select

from thevault import migrations, models
from thevault.db import Base, SessionLocal, engine, init_db

DUMP_090 = Path(__file__).parent / "fixtures" / "vault-0.9.0.sql"


def schema(path) -> dict:
    """Every table's columns, indexes and foreign keys, as SQLite reports them."""
    con = sqlite3.connect(path)
    out = {}
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    for t in tables:
        columns = sorted(
            (name, type_.upper(), bool(notnull), default, pk)
            for _cid, name, type_, notnull, default, pk in con.execute(f'PRAGMA table_info("{t}")')
        )
        indexes = sorted(
            (name, bool(unique), tuple(r[2] for r in con.execute(f'PRAGMA index_info("{name}")')))
            for _seq, name, unique, _origin, _partial in con.execute(f'PRAGMA index_list("{t}")')
        )
        keys = sorted((r[2], r[3], r[4], r[6]) for r in con.execute(f'PRAGMA foreign_key_list("{t}")'))
        out[t] = {"columns": columns, "indexes": indexes, "keys": keys}
    con.close()
    return out


def models_schema(tmp_path) -> dict:
    path = tmp_path / "models.db"
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    eng.dispose()
    return schema(path)


def load_090(path) -> None:
    con = sqlite3.connect(path)
    con.executescript(DUMP_090.read_text(encoding="utf-8"))
    con.close()


def test_a_new_database_matches_the_models(tmp_path):
    path = tmp_path / "new.db"
    assert migrations.upgrade(path) == 0
    assert migrations.version_of(path) == migrations.LATEST
    assert schema(path) == models_schema(tmp_path)


def test_a_database_made_by_090_upgrades_with_everything_kept(tmp_path):
    path = tmp_path / "old.db"
    load_090(path)
    assert migrations.version_of(path) == 0
    assert migrations.upgrade(path) == 0
    assert migrations.version_of(path) == migrations.LATEST
    assert schema(path) == models_schema(tmp_path)

    con = sqlite3.connect(path)
    assert con.execute("SELECT username, role FROM users ORDER BY id").fetchall() == [
        ("Boss", "admin"),
        ("Kid", "user"),
    ]
    assert con.execute("SELECT status, request_status FROM marks ORDER BY id").fetchall() == [
        ("own", None),
        ("want", "pending"),
    ]
    # Marks from before step 8 were last changed and saved when they were made.
    assert con.execute(
        "SELECT changed_at = created_at AND saved_at = created_at FROM marks ORDER BY id"
    ).fetchall() == [(1,), (1,)]
    assert con.execute("SELECT value FROM settings WHERE key = 'first_region'").fetchone() == ("eu",)
    for table, rows in {
        "games": 2,
        "game_versions": 1,
        "server_games": 1,
        "igdb_matches": 1,
        "consoles": 1,
    }.items():
        assert con.execute(f"SELECT count(*) FROM {table}").fetchone() == (rows,), table
    con.close()

    # A second start changes nothing.
    assert migrations.upgrade(path) == migrations.LATEST


def test_the_app_starts_on_a_090_database():
    """The same through the app's own start: the ORM reads the old rows."""
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA user_version = 0")
    engine.dispose()
    load_090(engine.url.database)
    init_db()
    assert migrations.version_of(engine.url.database) == migrations.LATEST
    with SessionLocal() as db:
        assert [u.username for u in db.scalars(select(models.User).order_by(models.User.id))] == [
            "Boss",
            "Kid",
        ]
        assert db.scalar(select(models.Mark).where(models.Mark.status == "want")).request_id == 12
        assert db.scalars(select(models.ApiKey)).all() == []
    # It was backed up first, in the data folder's backups folder.
    from thevault.services import backups

    assert [b["kind"] for b in backups.list_all()] == ["before-upgrade"]


def test_a_database_from_a_newer_version_is_refused_untouched(tmp_path):
    path = tmp_path / "newer.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE future (id INTEGER)")
    con.execute(f"PRAGMA user_version = {migrations.LATEST + 1}")
    con.close()
    with pytest.raises(migrations.NewerDatabase, match="newer version"):
        migrations.upgrade(path)
    assert migrations.version_of(path) == migrations.LATEST + 1


def test_a_database_older_than_090_gets_the_columns_it_lacks(tmp_path):
    path = tmp_path / "older.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE users (id INTEGER NOT NULL, username_key VARCHAR(64) NOT NULL, username VARCHAR(64) NOT NULL, "
        "password_hash VARCHAR(255) NOT NULL, role VARCHAR(16) NOT NULL, is_active BOOLEAN NOT NULL, "
        "must_change_password BOOLEAN NOT NULL, session_epoch INTEGER NOT NULL, created_at DATETIME NOT NULL, "
        "PRIMARY KEY (id))"
    )
    con.close()
    migrations.upgrade(path)
    con = sqlite3.connect(path)
    columns = {r[1] for r in con.execute("PRAGMA table_info(users)")}
    con.close()
    assert {"display_name", "requestarr_name", "requestarr_ref", "server_games_mine"} <= columns


# ---- The backup before an upgrade ----


def zips(folder: Path) -> list[Path]:
    return sorted(folder.glob("*.zip")) if folder.is_dir() else []


def manifest(path: Path) -> dict:
    import json
    import zipfile

    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read("backup.json"))


def test_a_090_database_is_backed_up_before_it_is_upgraded(tmp_path):
    from thevault import __version__
    from thevault.services import backups

    path = tmp_path / "vault.db"
    load_090(path)
    migrations.upgrade(path)

    (backup,) = zips(tmp_path / "backups")
    # 0.9.0 didn't record its version, so the name can't say it.
    assert backups.NAME.match(backup.name).group(3) == "before-upgrade"
    assert backup.name.endswith("-before-upgrade.zip")
    m = manifest(backup)
    assert m["kind"] == "before-upgrade" and m["schema"] == 0
    assert m["version"] is None and m["made_by"] == __version__
    assert m["counts"]["profiles"] == 2 and m["counts"]["marks"] == 2

    # Each start records its version, so the next upgrade can name it.
    con = sqlite3.connect(path)
    assert migrations.last_version(con) == __version__
    con.close()
    # Nothing to upgrade on the next start, so no second backup.
    migrations.upgrade(path)
    assert len(zips(tmp_path / "backups")) == 1


def test_the_backup_is_named_for_the_version_that_last_ran_the_database(tmp_path):
    from thevault.services import backups

    path = tmp_path / "vault.db"
    migrations.upgrade(path)
    con = sqlite3.connect(path)
    con.execute("UPDATE settings SET value = '0.9.1' WHERE key = ?", (migrations.VERSION_KEY,))
    con.execute(f"PRAGMA user_version = {migrations.LATEST - 1}")
    con.commit()
    con.close()

    migrations.upgrade(path)
    (backup,) = zips(tmp_path / "backups")
    assert backup.name.endswith("-before-upgrade-from-0.9.1.zip")
    assert backups.NAME.match(backup.name)
    m = manifest(backup)
    assert m["version"] == "0.9.1" and m["schema"] == migrations.LATEST - 1
    assert migrations.version_of(path) == migrations.LATEST


def test_an_odd_recorded_version_stays_out_of_the_file_name(tmp_path):
    path = tmp_path / "vault.db"
    migrations.upgrade(path)
    con = sqlite3.connect(path)
    con.execute("UPDATE settings SET value = '../../x' WHERE key = ?", (migrations.VERSION_KEY,))
    con.execute(f"PRAGMA user_version = {migrations.LATEST - 1}")
    con.commit()
    con.close()
    migrations.upgrade(path)
    (backup,) = zips(tmp_path / "backups")
    assert backup.name.endswith("-before-upgrade.zip")
    assert manifest(backup)["version"] is None


def test_a_new_database_is_not_backed_up(tmp_path):
    migrations.upgrade(tmp_path / "vault.db")
    assert zips(tmp_path / "backups") == []


def test_no_upgrade_happens_when_the_backup_fails(tmp_path, monkeypatch):
    from thevault.services import backups

    path = tmp_path / "vault.db"
    load_090(path)

    def refuse(*args, **kwargs):
        raise PermissionError(13, "Permission denied", str(tmp_path / "backups"))

    monkeypatch.setattr(backups, "make", refuse)
    with pytest.raises(migrations.BackupFailed) as caught:
        migrations.upgrade(path)
    assert migrations.version_of(path) == 0
    assert "nothing was changed" in caught.value.summary
    assert "isn't allowed to write" in caught.value.summary
    # No paths on a page anyone can see.
    assert str(tmp_path) not in caught.value.summary


def test_a_failed_step_is_undone_and_names_the_backup(tmp_path, monkeypatch):
    path = tmp_path / "vault.db"
    load_090(path)

    def broken(con):
        con.execute("CREATE TABLE half_done (id INTEGER)")
        raise sqlite3.OperationalError("no such thing")

    steps = list(migrations.MIGRATIONS)
    steps[-1] = (steps[-1][0], steps[-1][1], broken)
    monkeypatch.setattr(migrations, "MIGRATIONS", tuple(steps))
    with pytest.raises(migrations.UpgradeFailed) as caught:
        migrations.upgrade(path)
    (backup,) = zips(tmp_path / "backups")
    assert backup.name in caught.value.summary
    assert caught.value.number == migrations.LATEST
    # The steps before it are kept; the failed one left nothing behind.
    assert migrations.version_of(path) == migrations.LATEST - 1
    con = sqlite3.connect(path)
    assert "half_done" not in {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
    con.close()
