"""Numbered schema migrations, counted in SQLite's own user_version.

Version 0 is a database from before migrations: The Vault 0.9.0 and older,
whose tables SQLAlchemy's create_all made. Each migration runs once, in
order, in its own transaction, and moves user_version to its number. A new
install runs them all from 0, so a new database and an upgraded one end up
the same; tests/test_migrations.py checks that against models.py and
upgrades a database The Vault 0.9.0 made (tests/fixtures/vault-0.9.0.sql).

Every change to models.py gets a migration here: add it to the end of
MIGRATIONS and never change one that has shipped. Write each so it can run
on a database that already has the change (IF NOT EXISTS, or check first).

Before the first step runs on a database that has data, The Vault backs it
up (services/backups.py, kind "before-upgrade", named for the version that
last ran it). If that backup fails, nothing is changed. Each start records
its version in the settings table, so the next upgrade knows the old one.
"""

from __future__ import annotations

import errno
import logging
import re
import sqlite3
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

# The settings row that says which version of The Vault last opened the database.
VERSION_KEY = "app.version"
VERSION_FORM = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$")


class StartProblem(Exception):
    """Something about the database that stops The Vault from starting
    normally. The app stays up and shows ``title``, ``summary`` and
    ``steps`` on every page instead (main.py), so the container doesn't
    restart over and over; the log has the details."""

    title = "The Vault can't open its database"

    def __init__(self, summary: str, steps: list[str]):
        super().__init__(summary)
        self.summary = summary
        self.steps = steps


class NewerDatabase(StartProblem):
    """The database was made by a newer The Vault than this one."""

    title = "This database is from a newer version of The Vault"

    def __init__(self, found: int):
        super().__init__(
            f"The database is at schema {found}, but this version of The Vault only knows up to "
            f"schema {LATEST}. It hasn't changed anything: run a newer version, or restore a backup "
            "this version made.",
            [
                "Run the newer version of The Vault again: the one that last opened this database.",
                "Or go back to before that version: stop The Vault, open the backups folder in The "
                "Vault's data folder, and find the newest backup whose name ends in "
                "\u201cbefore-upgrade-from-\u201d and this version's number. Take vault.db out of that "
                "zip, put it in place of the vault.db in the data folder, and start The Vault again.",
            ],
        )
        self.found = found


def _reason(error: BaseException) -> str:
    """A cause in plain words, without file paths (the page is open to
    anyone who can reach the server; the log has the full text)."""
    if isinstance(error, PermissionError):
        return "The Vault isn't allowed to write in its backups folder."
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "The disk is full."
    if isinstance(error, sqlite3.DatabaseError):
        return "SQLite couldn't read the database."
    return "The details are in The Vault's log."


class BackupFailed(StartProblem):
    title = "The Vault couldn't back up its database before upgrading it"

    def __init__(self, start: int, error: BaseException):
        super().__init__(
            f"This version upgrades the database from schema {start} to {LATEST}, and backs it up "
            f"first. The backup didn't work, so nothing was changed. {_reason(error)}",
            [
                "Check that the data folder has free space and that The Vault can write to it "
                "(the backups folder is inside it).",
                "Restart The Vault. It tries the backup again, then the upgrade.",
            ],
        )


class UpgradeFailed(StartProblem):
    title = "The database upgrade didn't finish"

    def __init__(self, number: int, about: str, backup_name: str | None, error: BaseException):
        saved = (
            f"The backup made just before the upgrade is {backup_name}, in the backups folder."
            if backup_name
            else "The database was new, so there was nothing to back up."
        )
        super().__init__(
            f"Upgrade step {number} ({about}) failed and was undone; the steps before it are kept. "
            f"{saved} {_reason(error)}",
            [
                "Restart The Vault to try the upgrade again.",
                "If it fails again, report it on The Vault's GitHub page with the log lines from this start.",
                "To go back to how things were, stop The Vault, take vault.db out of that backup, "
                "put it in place of the vault.db in the data folder, and run the version you had "
                "before.",
            ],
        )
        self.number = number


# The tables and indexes of The Vault 0.9.0, as create_all made them.
BASELINE = (
    """CREATE TABLE IF NOT EXISTS users (
	id INTEGER NOT NULL,
	username_key VARCHAR(64) NOT NULL,
	username VARCHAR(64) NOT NULL,
	display_name VARCHAR(128),
	password_hash VARCHAR(255) NOT NULL,
	role VARCHAR(16) NOT NULL,
	is_active BOOLEAN NOT NULL,
	must_change_password BOOLEAN NOT NULL,
	session_epoch INTEGER NOT NULL,
	created_at DATETIME NOT NULL,
	last_login_at DATETIME,
	password_changed_at DATETIME,
	server_games_mine BOOLEAN,
	requestarr_name VARCHAR(64),
	requestarr_ref VARCHAR(32),
	PRIMARY KEY (id)
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username_key ON users (username_key)""",
    """CREATE TABLE IF NOT EXISTS pictures (
	id INTEGER NOT NULL,
	commons_file VARCHAR(255) NOT NULL,
	page_url VARCHAR(500),
	artist VARCHAR(500),
	license VARCHAR(128),
	license_url VARCHAR(500),
	path VARCHAR(255),
	fetched_at DATETIME,
	PRIMARY KEY (id)
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_pictures_commons_file ON pictures (commons_file)""",
    """CREATE TABLE IF NOT EXISTS load_runs (
	id INTEGER NOT NULL,
	source VARCHAR(32) NOT NULL,
	started_at DATETIME NOT NULL,
	finished_at DATETIME,
	ok BOOLEAN,
	stage VARCHAR(255),
	counts TEXT,
	problems TEXT,
	error VARCHAR(1000),
	PRIMARY KEY (id)
)""",
    """CREATE INDEX IF NOT EXISTS ix_load_runs_source ON load_runs (source)""",
    """CREATE TABLE IF NOT EXISTS settings (
	"key" VARCHAR(64) NOT NULL,
	value TEXT NOT NULL,
	PRIMARY KEY ("key")
)""",
    """CREATE TABLE IF NOT EXISTS igdb_games (
	id INTEGER NOT NULL,
	name VARCHAR(500) NOT NULL,
	url VARCHAR(500),
	cover VARCHAR(64),
	data TEXT NOT NULL,
	read_at DATETIME NOT NULL,
	PRIMARY KEY (id)
)""",
    """CREATE TABLE IF NOT EXISTS companies (
	id INTEGER NOT NULL,
	wikidata_id VARCHAR(16),
	slug VARCHAR(160) NOT NULL,
	name VARCHAR(255) NOT NULL,
	country VARCHAR(128),
	founded VARCHAR(10),
	wikipedia_title VARCHAR(255),
	logo_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(logo_id) REFERENCES pictures (id) ON DELETE SET NULL
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_companies_wikidata_id ON companies (wikidata_id)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_companies_slug ON companies (slug)""",
    """CREATE TABLE IF NOT EXISTS igdb_images (
	image_id VARCHAR(64) NOT NULL,
	igdb_id INTEGER NOT NULL,
	kind VARCHAR(16) NOT NULL,
	PRIMARY KEY (image_id),
	FOREIGN KEY(igdb_id) REFERENCES igdb_games (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_igdb_images_igdb_id ON igdb_images (igdb_id)""",
    """CREATE TABLE IF NOT EXISTS consoles (
	id INTEGER NOT NULL,
	slug VARCHAR(32) NOT NULL,
	name VARCHAR(128) NOT NULL,
	short_name VARCHAR(32) NOT NULL,
	kind VARCHAR(16) NOT NULL,
	generation INTEGER NOT NULL,
	media VARCHAR(64),
	maker_name VARCHAR(128) NOT NULL,
	maker_id INTEGER,
	wikidata_id VARCHAR(16),
	wikipedia_title VARCHAR(255),
	intro TEXT,
	released VARCHAR(10),
	released_na VARCHAR(10),
	released_eu VARCHAR(10),
	released_jp VARCHAR(10),
	discontinued VARCHAR(10),
	units_sold BIGINT,
	follows_qid VARCHAR(16),
	followed_by_qid VARCHAR(16),
	igdb_platforms VARCHAR(64),
	picture_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(maker_id) REFERENCES companies (id) ON DELETE SET NULL,
	FOREIGN KEY(picture_id) REFERENCES pictures (id) ON DELETE SET NULL
)""",
    """CREATE INDEX IF NOT EXISTS ix_consoles_wikidata_id ON consoles (wikidata_id)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_consoles_slug ON consoles (slug)""",
    """CREATE TABLE IF NOT EXISTS series (
	id INTEGER NOT NULL,
	wikidata_id VARCHAR(16) NOT NULL,
	slug VARCHAR(160) NOT NULL,
	name VARCHAR(255) NOT NULL,
	started VARCHAR(10),
	wikipedia_title VARCHAR(255),
	developer_id INTEGER,
	publisher_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(developer_id) REFERENCES companies (id) ON DELETE SET NULL,
	FOREIGN KEY(publisher_id) REFERENCES companies (id) ON DELETE SET NULL
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_series_wikidata_id ON series (wikidata_id)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_series_slug ON series (slug)""",
    """CREATE TABLE IF NOT EXISTS games (
	id INTEGER NOT NULL,
	console_id INTEGER NOT NULL,
	list_key VARCHAR(400) NOT NULL,
	slug VARCHAR(200) NOT NULL,
	title VARCHAR(255) NOT NULL,
	title_na VARCHAR(255),
	title_eu VARCHAR(255),
	title_jp VARCHAR(255),
	variant VARCHAR(120),
	sort_title VARCHAR(255) NOT NULL,
	regions VARCHAR(500) NOT NULL,
	in_na BOOLEAN NOT NULL,
	in_eu BOOLEAN NOT NULL,
	in_jp BOOLEAN NOT NULL,
	unlicensed BOOLEAN NOT NULL,
	source VARCHAR(16) NOT NULL,
	listed BOOLEAN NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (console_id, list_key),
	UNIQUE (console_id, slug),
	FOREIGN KEY(console_id) REFERENCES consoles (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_games_console_id ON games (console_id)""",
    """CREATE INDEX IF NOT EXISTS ix_games_sort_title ON games (sort_title)""",
    """CREATE TABLE IF NOT EXISTS game_versions (
	id INTEGER NOT NULL,
	game_id INTEGER NOT NULL,
	name VARCHAR(500) NOT NULL,
	title VARCHAR(255) NOT NULL,
	regions VARCHAR(500) NOT NULL,
	languages VARCHAR(128),
	revision VARCHAR(64),
	serial VARCHAR(128),
	size BIGINT,
	discs INTEGER NOT NULL,
	unlicensed BOOLEAN NOT NULL,
	crc32 VARCHAR(8),
	sha1 VARCHAR(40),
	list_name VARCHAR(255) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_game_versions_sha1 ON game_versions (sha1)""",
    """CREATE INDEX IF NOT EXISTS ix_game_versions_game_id ON game_versions (game_id)""",
    """CREATE TABLE IF NOT EXISTS marks (
	id INTEGER NOT NULL,
	user_id INTEGER NOT NULL,
	game_id INTEGER NOT NULL,
	status VARCHAR(8) NOT NULL,
	created_at DATETIME NOT NULL,
	request_id INTEGER,
	request_status VARCHAR(16),
	request_note VARCHAR(500),
	PRIMARY KEY (id),
	UNIQUE (user_id, game_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_marks_game_id ON marks (game_id)""",
    """CREATE INDEX IF NOT EXISTS ix_marks_user_id ON marks (user_id)""",
    """CREATE TABLE IF NOT EXISTS server_games (
	game_id INTEGER NOT NULL,
	console_id INTEGER NOT NULL,
	status VARCHAR(8) NOT NULL,
	arcadarr_id INTEGER,
	PRIMARY KEY (game_id),
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE,
	FOREIGN KEY(console_id) REFERENCES consoles (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_server_games_console_id ON server_games (console_id)""",
    """CREATE TABLE IF NOT EXISTS igdb_matches (
	game_id INTEGER NOT NULL,
	console_id INTEGER NOT NULL,
	igdb_id INTEGER NOT NULL,
	how VARCHAR(8) NOT NULL,
	PRIMARY KEY (game_id),
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE,
	FOREIGN KEY(console_id) REFERENCES consoles (id) ON DELETE CASCADE,
	FOREIGN KEY(igdb_id) REFERENCES igdb_games (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_igdb_matches_igdb_id ON igdb_matches (igdb_id)""",
    """CREATE INDEX IF NOT EXISTS ix_igdb_matches_console_id ON igdb_matches (console_id)""",
)


def _add_missing_columns(con: sqlite3.Connection, statements: tuple[str, ...]) -> None:
    """Columns the statements' tables have and the database's don't: from an
    install older than 0.9.0, which added new columns as it went. Only
    columns that may be empty (or have a default) can be added."""
    model = sqlite3.connect(":memory:")
    for sql in statements:
        model.execute(sql)
    for (table,) in model.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
        have = {row[1] for row in con.execute(f'PRAGMA table_info("{table}")')}
        for _cid, name, type_, notnull, default, _pk in model.execute(f'PRAGMA table_info("{table}")'):
            if name in have:
                continue
            if notnull and default is None:
                log.warning("schema: can't add NOT NULL column %s.%s to an old database", table, name)
                continue
            extra = f" DEFAULT {default}" if default is not None else ""
            con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {type_}{extra}')
            log.info("schema: added %s.%s", table, name)
    model.close()


def _baseline(con: sqlite3.Connection) -> None:
    for sql in BASELINE:
        con.execute(sql)
    _add_missing_columns(con, BASELINE)


API_KEYS = (
    """CREATE TABLE IF NOT EXISTS api_keys (
	id INTEGER NOT NULL,
	user_id INTEGER NOT NULL,
	name VARCHAR(64) NOT NULL,
	prefix VARCHAR(16) NOT NULL,
	key_hash VARCHAR(64) NOT NULL,
	created_at DATETIME NOT NULL,
	last_used_at DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_api_keys_key_hash ON api_keys (key_hash)",
    "CREATE INDEX IF NOT EXISTS ix_api_keys_user_id ON api_keys (user_id)",
)


def _api_keys(con: sqlite3.Connection) -> None:
    for sql in API_KEYS:
        con.execute(sql)


PLAYS = (
    """CREATE TABLE IF NOT EXISTS plays (
	id INTEGER NOT NULL,
	user_id INTEGER NOT NULL,
	game_id INTEGER NOT NULL,
	status VARCHAR(10) NOT NULL,
	started_on DATE,
	finished_on DATE,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (user_id, game_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS ix_plays_game_id ON plays (game_id)",
    "CREATE INDEX IF NOT EXISTS ix_plays_user_id ON plays (user_id)",
)


def _plays(con: sqlite3.Connection) -> None:
    for sql in PLAYS:
        con.execute(sql)


IGDB_RELATED = (
    """CREATE TABLE IF NOT EXISTS igdb_related (
	igdb_id INTEGER NOT NULL,
	kind VARCHAR(16) NOT NULL,
	other_id INTEGER NOT NULL,
	PRIMARY KEY (igdb_id, kind, other_id),
	FOREIGN KEY(igdb_id) REFERENCES igdb_games (id) ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS ix_igdb_related_other_id ON igdb_related (other_id)",
)


def _igdb_related(con: sqlite3.Connection) -> None:
    # Filled by the next IGDB reading, which this version asks for at once.
    for sql in IGDB_RELATED:
        con.execute(sql)


EVENTS = (
    """CREATE TABLE IF NOT EXISTS events (
	id INTEGER NOT NULL,
	at DATETIME NOT NULL,
	user_id INTEGER,
	who VARCHAR(64),
	action VARCHAR(40) NOT NULL,
	target_user_id INTEGER,
	target VARCHAR(200),
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL,
	FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL
)""",
    "CREATE INDEX IF NOT EXISTS ix_events_at ON events (at)",
    "CREATE INDEX IF NOT EXISTS ix_events_user_id ON events (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_events_target_user_id ON events (target_user_id)",
)


def _language_and_events(con: sqlite3.Connection) -> None:
    # Each person's language (empty follows the browser), and System > Events.
    have = {row[1] for row in con.execute('PRAGMA table_info("users")')}
    if "language" not in have:
        con.execute('ALTER TABLE "users" ADD COLUMN "language" VARCHAR(16)')
    for sql in EVENTS:
        con.execute(sql)


FILTERS = (
    """CREATE TABLE IF NOT EXISTS game_facts (
	game_id INTEGER NOT NULL,
	console_id INTEGER NOT NULL,
	igdb_id INTEGER NOT NULL,
	year INTEGER,
	released VARCHAR(10),
	released_na VARCHAR(10),
	released_eu VARCHAR(10),
	released_jp VARCHAR(10),
	critic_score INTEGER,
	critic_count INTEGER,
	user_score INTEGER,
	user_count INTEGER,
	single BOOLEAN,
	multiplayer BOOLEAN,
	coop BOOLEAN,
	max_players INTEGER,
	coop_players INTEGER,
	PRIMARY KEY (game_id),
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE,
	FOREIGN KEY(console_id) REFERENCES consoles (id) ON DELETE CASCADE,
	FOREIGN KEY(igdb_id) REFERENCES igdb_games (id) ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS ix_game_facts_console_id ON game_facts (console_id)",
    "CREATE INDEX IF NOT EXISTS ix_game_facts_igdb_id ON game_facts (igdb_id)",
    "CREATE INDEX IF NOT EXISTS ix_game_facts_year ON game_facts (year)",
    """CREATE TABLE IF NOT EXISTS game_tags (
	game_id INTEGER NOT NULL,
	kind VARCHAR(8) NOT NULL,
	name VARCHAR(64) NOT NULL,
	PRIMARY KEY (game_id, kind, name),
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS ix_game_tags_kind_name ON game_tags (kind, name)",
)


def _filters_and_forms(con: sqlite3.Connection) -> None:
    # The tables the filters read, left empty: the app fills them from the
    # IGDB details it already has (services/facts.py), so working that out
    # can change later without a new step here. Marks made before this say
    # nothing about shelf or file.
    have = {row[1] for row in con.execute('PRAGMA table_info("marks")')}
    if "form" not in have:
        con.execute('ALTER TABLE "marks" ADD COLUMN "form" VARCHAR(8)')
    for sql in FILTERS:
        con.execute(sql)


def _pick_together(con: sqlite3.Connection) -> None:
    # Each person's picking-together switch; empty until they choose, which
    # follows models.PICK_TOGETHER_DEFAULT (off).
    have = {row[1] for row in con.execute('PRAGMA table_info("users")')}
    if "pick_together" not in have:
        con.execute('ALTER TABLE "users" ADD COLUMN "pick_together" BOOLEAN')


MARK_TIMES = (
    """CREATE TABLE IF NOT EXISTS mark_removals (
	user_id INTEGER NOT NULL,
	game_id INTEGER NOT NULL,
	removed_at DATETIME NOT NULL,
	saved_at DATETIME NOT NULL,
	PRIMARY KEY (user_id, game_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS ix_mark_removals_game_id ON mark_removals (game_id)",
)


def _mark_times(con: sqlite3.Connection) -> None:
    # When each mark was last changed and saved, for the phone app's sync;
    # a mark made before this was last changed when it was made.
    have = {row[1] for row in con.execute('PRAGMA table_info("marks")')}
    for column in ("changed_at", "saved_at"):
        if column not in have:
            con.execute(f'ALTER TABLE "marks" ADD COLUMN "{column}" DATETIME')
    con.execute("UPDATE marks SET changed_at = created_at WHERE changed_at IS NULL")
    con.execute("UPDATE marks SET saved_at = created_at WHERE saved_at IS NULL")
    for sql in MARK_TIMES:
        con.execute(sql)


GAME_HIDES = (
    """CREATE TABLE IF NOT EXISTS game_hides (
	user_id INTEGER NOT NULL,
	game_id INTEGER NOT NULL,
	kind VARCHAR(10) NOT NULL,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (user_id, game_id, kind),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS ix_game_hides_game_id ON game_hides (game_id)",
)


def _ratings(con: sqlite3.Connection) -> None:
    # Each person's own rating on their play row ("played" needs no column:
    # it is one more status word), the controller their ratings are drawn
    # with, sharing them with the house, and games set aside.
    have = {row[1] for row in con.execute('PRAGMA table_info("plays")')}
    if "rating" not in have:
        con.execute('ALTER TABLE "plays" ADD COLUMN "rating" INTEGER')
    have = {row[1] for row in con.execute('PRAGMA table_info("users")')}
    if "controller_style" not in have:
        con.execute('ALTER TABLE "users" ADD COLUMN "controller_style" VARCHAR(10)')
    if "share_ratings" not in have:
        con.execute('ALTER TABLE "users" ADD COLUMN "share_ratings" BOOLEAN')
    for sql in GAME_HIDES:
        con.execute(sql)


SIGN_INS = (
    """CREATE TABLE IF NOT EXISTS sign_ins (
	id INTEGER NOT NULL,
	user_id INTEGER NOT NULL,
	sid_hash VARCHAR(64) NOT NULL,
	kind VARCHAR(8) NOT NULL,
	label VARCHAR(64) NOT NULL,
	created_at DATETIME NOT NULL,
	last_seen_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_sign_ins_sid_hash ON sign_ins (sid_hash)",
    "CREATE INDEX IF NOT EXISTS ix_sign_ins_user_id ON sign_ins (user_id)",
)


def _sign_ins(con: sqlite3.Connection) -> None:
    # Each sign-in kept on the server, so signing out ends it there. Cookies
    # from before this carry no sign-in id: everyone signs in once more.
    for sql in SIGN_INS:
        con.execute(sql)


# (number, what it does, the step). Append only.
MIGRATIONS: tuple[tuple[int, str, Callable[[sqlite3.Connection], None]], ...] = (
    (1, "the tables of The Vault 0.9.0", _baseline),
    (2, "API keys", _api_keys),
    (3, "play status per profile", _plays),
    (4, "related games from IGDB", _igdb_related),
    (5, "each person's language and the events list", _language_and_events),
    (6, "game filters, and owning a game on the shelf or as a file", _filters_and_forms),
    (7, "picking games together, each person's own switch", _pick_together),
    (8, "when each mark changed, and marks taken off, for the phone app", _mark_times),
    (9, "ratings, the Played status, rating controllers and games set aside", _ratings),
    (10, "each sign-in kept on the server, so signing out ends it", _sign_ins),
)
LATEST = MIGRATIONS[-1][0]


def version_of(path: Path | str) -> int:
    con = sqlite3.connect(path)
    try:
        return con.execute("PRAGMA user_version").fetchone()[0]
    finally:
        con.close()


def _tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def last_version(con: sqlite3.Connection) -> str | None:
    """The version of The Vault that last opened this database, when it
    recorded one (0.9.0 didn't)."""
    if "settings" not in _tables(con):
        return None
    row = con.execute('SELECT value FROM settings WHERE "key" = ?', (VERSION_KEY,)).fetchone()
    return row[0] if row and VERSION_FORM.match(row[0] or "") else None


def _record_version(con: sqlite3.Connection) -> None:
    from . import __version__

    con.execute(
        'INSERT INTO settings ("key", value) VALUES (?, ?) '
        'ON CONFLICT("key") DO UPDATE SET value = excluded.value',
        (VERSION_KEY, __version__),
    )


def upgrade(path: Path | str, backup: bool = True) -> int:
    """Bring the database at ``path`` up to LATEST (making it when it's
    new), backing it up first when it has data and ``backup`` is on.
    Returns the version it was at. Raises NewerDatabase for one made by a
    newer version, without touching it, BackupFailed when the backup didn't
    work (nothing changed), and UpgradeFailed when a step failed (that step
    undone)."""
    con = sqlite3.connect(path, isolation_level=None, timeout=30)
    try:
        con.execute("PRAGMA foreign_keys = OFF")
        start = con.execute("PRAGMA user_version").fetchone()[0]
        if start > LATEST:
            raise NewerDatabase(start)
        saved = None
        if start < LATEST and backup and _tables(con):
            from .services import backups

            old = last_version(con)
            try:
                saved = backups.make("before-upgrade", source=Path(path), version=old)["name"]
            except Exception as e:
                log.exception("schema: the backup before upgrading from schema %s failed", start)
                raise BackupFailed(start, e) from e
            log.info("schema: backed up as %s before upgrading from schema %s", saved, start)
        for number, about, step in MIGRATIONS:
            if number <= start:
                continue
            con.execute("BEGIN IMMEDIATE")
            try:
                step(con)
                con.execute(f"PRAGMA user_version = {number}")
                con.execute("COMMIT")
            except Exception as e:
                con.execute("ROLLBACK")
                log.exception("schema: migration %s (%s) failed and was undone", number, about)
                raise UpgradeFailed(number, about, saved, e) from e
            if start:
                log.info("schema: migration %s done (%s)", number, about)
        _record_version(con)
        return start
    finally:
        con.close()
