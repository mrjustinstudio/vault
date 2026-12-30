-- A database as The Vault 0.9.0 made it (made with 0.9.0's own code, Dec 27).
-- tests/test_migrations.py upgrades it to the current schema.
BEGIN TRANSACTION;
CREATE TABLE companies (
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
);
INSERT INTO "companies" VALUES(1,'Q8093','nintendo','Nintendo','Japan','1889-09-23',NULL,NULL);
CREATE TABLE consoles (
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
);
INSERT INTO "consoles" VALUES(1,'nes','Nintendo Entertainment System','NES','home',3,NULL,'Nintendo',1,'Q172742',NULL,NULL,'1983-07-15','1985-10-18',NULL,NULL,NULL,NULL,NULL,NULL,'18',1);
CREATE TABLE game_versions (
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
);
INSERT INTO "game_versions" VALUES(1,1,'Super Mario Bros. (World)','Super Mario Bros.','World',NULL,NULL,NULL,40976,1,0,'3337ec46','ea343f4e445a9050d4b4fbac2c77d0693b1d0922','Nintendo - NES');
CREATE TABLE games (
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
);
INSERT INTO "games" VALUES(1,1,'super mario bros.','super-mario-bros','Super Mario Bros.','Super Mario Bros.',NULL,NULL,NULL,'super mario bros','USA, Europe, Japan',1,1,1,0,'nointro',1);
INSERT INTO "games" VALUES(2,1,'legend of zelda, the','the-legend-of-zelda','The Legend of Zelda',NULL,NULL,NULL,NULL,'legend of zelda','USA',1,0,0,0,'nointro',1);
CREATE TABLE igdb_games (
	id INTEGER NOT NULL, 
	name VARCHAR(500) NOT NULL, 
	url VARCHAR(500), 
	cover VARCHAR(64), 
	data TEXT NOT NULL, 
	read_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "igdb_games" VALUES(1074,'Super Mario Bros.','https://www.igdb.com/games/super-mario-bros','co1zjk','{"summary": "A plumber."}','2026-12-27 04:00:00.000000');
CREATE TABLE igdb_images (
	image_id VARCHAR(64) NOT NULL, 
	igdb_id INTEGER NOT NULL, 
	kind VARCHAR(16) NOT NULL, 
	PRIMARY KEY (image_id), 
	FOREIGN KEY(igdb_id) REFERENCES igdb_games (id) ON DELETE CASCADE
);
INSERT INTO "igdb_images" VALUES('co1zjk',1074,'cover');
CREATE TABLE igdb_matches (
	game_id INTEGER NOT NULL, 
	console_id INTEGER NOT NULL, 
	igdb_id INTEGER NOT NULL, 
	how VARCHAR(8) NOT NULL, 
	PRIMARY KEY (game_id), 
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE, 
	FOREIGN KEY(console_id) REFERENCES consoles (id) ON DELETE CASCADE, 
	FOREIGN KEY(igdb_id) REFERENCES igdb_games (id) ON DELETE CASCADE
);
INSERT INTO "igdb_matches" VALUES(1,1,1074,'exact');
CREATE TABLE load_runs (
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
);
INSERT INTO "load_runs" VALUES(1,'games','2026-12-27 04:00:00.000000','2026-12-27 04:00:00.000000',1,'Done','{"games": 2}',NULL,NULL);
CREATE TABLE marks (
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
);
INSERT INTO "marks" VALUES(1,1,1,'own','2026-12-27 04:00:00.000000',NULL,NULL,NULL);
INSERT INTO "marks" VALUES(2,2,2,'want','2026-12-27 04:00:00.000000',12,'pending',NULL);
CREATE TABLE pictures (
	id INTEGER NOT NULL, 
	commons_file VARCHAR(255) NOT NULL, 
	page_url VARCHAR(500), 
	artist VARCHAR(500), 
	license VARCHAR(128), 
	license_url VARCHAR(500), 
	path VARCHAR(255), 
	fetched_at DATETIME, 
	PRIMARY KEY (id)
);
INSERT INTO "pictures" VALUES(1,'NES-Console-Set.jpg',NULL,'Evan-Amos','Public domain',NULL,'pictures/nes.jpg','2026-12-27 04:00:00.000000');
CREATE TABLE series (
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
);
INSERT INTO "series" VALUES(1,'Q11168','super-mario','Super Mario','1985',NULL,1,NULL);
CREATE TABLE server_games (
	game_id INTEGER NOT NULL, 
	console_id INTEGER NOT NULL, 
	status VARCHAR(8) NOT NULL, 
	arcadarr_id INTEGER, 
	PRIMARY KEY (game_id), 
	FOREIGN KEY(game_id) REFERENCES games (id) ON DELETE CASCADE, 
	FOREIGN KEY(console_id) REFERENCES consoles (id) ON DELETE CASCADE
);
INSERT INTO "server_games" VALUES(1,1,'owned',99);
CREATE TABLE settings (
	"key" VARCHAR(64) NOT NULL, 
	value TEXT NOT NULL, 
	PRIMARY KEY ("key")
);
INSERT INTO "settings" VALUES('first_region','eu');
INSERT INTO "settings" VALUES('session_secret','not-a-real-secret');
INSERT INTO "settings" VALUES('connections.contact','owner@example.invalid');
INSERT INTO "settings" VALUES('connections.igdb.client_id','fake-client-id');
INSERT INTO "settings" VALUES('games.lists_seen','abc123');
CREATE TABLE users (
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
);
INSERT INTO "users" VALUES(1,'boss','Boss',NULL,'pbkdf2_sha256$1000$c2FsdA$aGFzaA','admin',1,0,0,'2026-12-28 02:40:02.433703',NULL,NULL,NULL,NULL,NULL);
INSERT INTO "users" VALUES(2,'kid','Kid','The kid','pbkdf2_sha256$1000$c2FsdA$aGFzaA','user',1,0,0,'2026-12-28 02:40:02.433707',NULL,NULL,NULL,'kid','7');
CREATE UNIQUE INDEX ix_users_username_key ON users (username_key);
CREATE UNIQUE INDEX ix_pictures_commons_file ON pictures (commons_file);
CREATE INDEX ix_load_runs_source ON load_runs (source);
CREATE UNIQUE INDEX ix_companies_wikidata_id ON companies (wikidata_id);
CREATE UNIQUE INDEX ix_companies_slug ON companies (slug);
CREATE INDEX ix_igdb_images_igdb_id ON igdb_images (igdb_id);
CREATE INDEX ix_consoles_wikidata_id ON consoles (wikidata_id);
CREATE UNIQUE INDEX ix_consoles_slug ON consoles (slug);
CREATE UNIQUE INDEX ix_series_wikidata_id ON series (wikidata_id);
CREATE UNIQUE INDEX ix_series_slug ON series (slug);
CREATE INDEX ix_games_console_id ON games (console_id);
CREATE INDEX ix_games_sort_title ON games (sort_title);
CREATE INDEX ix_game_versions_sha1 ON game_versions (sha1);
CREATE INDEX ix_game_versions_game_id ON game_versions (game_id);
CREATE INDEX ix_marks_game_id ON marks (game_id);
CREATE INDEX ix_marks_user_id ON marks (user_id);
CREATE INDEX ix_server_games_console_id ON server_games (console_id);
CREATE INDEX ix_igdb_matches_igdb_id ON igdb_matches (igdb_id);
CREATE INDEX ix_igdb_matches_console_id ON igdb_matches (console_id);
COMMIT;
