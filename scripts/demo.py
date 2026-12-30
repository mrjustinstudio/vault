"""A demo copy of The Vault for screenshots and guides, with made-up people.

    python scripts/demo.py <new data folder> --catalog <a vault.db>
    python scripts/demo.py <same data folder>              (start it again)

It answers only on this computer (http://127.0.0.1:6810, or --port), with
background jobs off, so it never reaches Arcadarr, Requestarr, IGDB or
Wikimedia. Nobody signs in: every visitor is the made-up admin "Alex"
(--as sam shows a plain member, --as riley someone switched off).

--catalog copies the game catalog (consoles, games, versions, series,
companies, IGDB facts) from another The Vault database. It only reads that
database, and it never reads its people, settings or keys. Console photos
and company logos become plain colored stand-ins, so no file is needed.
Then it adds made-up people, owned and wanted games, play status, requests
in every state, events, "connected" Arcadarr/Requestarr/IGDB with
made-up addresses on 192.0.2.x (set aside for examples, never a
real device) and keys that are just letters, IGDB pictures off, and
finished data loads. Nothing in it is anyone's real data.

Not part of the image: the Docker image copies only backend/.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
import struct
import sys
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = [
    "companies",
    "consoles",
    "series",
    "games",
    "game_versions",
    "igdb_games",
    "igdb_images",
    "igdb_matches",
    "igdb_related",
]
PEOPLE = (
    ("alex", "Alex", "admin", 1),
    ("sam", "Sam", "user", 1),
    ("riley", "Riley", "user", 0),
)
NOW = datetime.now(UTC).replace(microsecond=0)


def stamp(days=0, hours=0, minutes=0) -> str:
    return (NOW - timedelta(days=days, hours=hours, minutes=minutes)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body))
            + kind
            + body
            + struct.pack(">I", zlib.crc32(kind + body))
        )

    raw = zlib.compress((b"\x00" + bytes(rgb) * width) * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", raw)
        + chunk(b"IEND", b"")
    )


def copy_catalog(con: sqlite3.Connection, catalog: Path) -> None:
    con.execute(
        "ATTACH DATABASE ? AS src", (f"file:{catalog.resolve().as_posix()}?mode=ro",)
    )
    theirs_tables = {
        r[0]
        for r in con.execute("SELECT name FROM src.sqlite_master WHERE type='table'")
    }
    for table in CATALOG:
        if table not in theirs_tables:
            continue
        mine = [r[1] for r in con.execute(f"PRAGMA main.table_info({table})")]
        theirs = {r[1] for r in con.execute(f"PRAGMA src.table_info({table})")}
        cols = ", ".join(
            c for c in mine if c in theirs and c not in ("picture_id", "logo_id")
        )
        con.execute(f"INSERT INTO main.{table} ({cols}) SELECT {cols} FROM src.{table}")
    con.commit()
    con.execute("DETACH DATABASE src")


def first_games(con, slug: str, n: int) -> list[int]:
    row = con.execute("SELECT id FROM consoles WHERE slug=?", (slug,)).fetchone()
    if row is None:
        return []
    return [
        r[0]
        for r in con.execute(
            "SELECT id FROM games WHERE console_id=? AND listed=1 ORDER BY sort_title LIMIT ?",
            (row[0], n),
        )
    ]


def seed(con: sqlite3.Connection, data: Path) -> None:
    ids = {}
    for key, name, role, active in PEOPLE:
        # "!" can't match any password: these people exist only for the demo.
        cur = con.execute(
            "INSERT INTO users (username_key, username, password_hash, role, is_active, must_change_password,"
            " session_epoch, created_at, server_games_mine) VALUES (?, ?, '!', ?, ?, 0, ?, ?, 0)",
            (key, name, role, active, secrets.randbelow(2**62) + 1, stamp(days=30)),
        )
        ids[key] = cur.lastrowid

    nes = first_games(con, "nes", 60)
    snes = first_games(con, "snes", 12)
    gb = first_games(con, "gb", 12)
    if not nes:
        nes = [
            r[0]
            for r in con.execute(
                "SELECT id FROM games WHERE listed=1 ORDER BY id LIMIT 60"
            )
        ]

    def mark(user, gid, status, request=None, note=None):
        con.execute(
            "INSERT INTO marks (user_id, game_id, status, created_at, request_status, request_note)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (ids[user], gid, status, stamp(days=3), request, note),
        )

    for gid in nes[0:5] + snes[0:3] + gb[0:2]:
        mark("alex", gid, "own")
    for gid, request, note in (
        (nes[6], "pending", None),
        (nes[7], "approved", None),
        (nes[8], "declined", "Not in Arcadarr's lists yet."),
        (nes[9], "available", None),
        (nes[10], None, None),
    ):
        mark("alex", gid, "want", request, note)
    for gid in nes[20:26] + gb[3:6]:
        mark("sam", gid, "own")
    for gid in nes[26:28]:
        mark("sam", gid, "want", "pending")

    for user, gid, status, started, finished in (
        ("alex", nes[1], "playing", 9, None),
        ("alex", nes[2], "finished", 40, 12),
        ("alex", nes[3], "backlog", None, None),
        ("alex", nes[11], "dropped", 30, 20),
        ("sam", nes[21], "playing", 2, None),
    ):
        con.execute(
            "INSERT INTO plays (user_id, game_id, status, started_on, finished_on, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                ids[user],
                gid,
                status,
                (NOW - timedelta(days=started)).date().isoformat() if started else None,
                (NOW - timedelta(days=finished)).date().isoformat()
                if finished
                else None,
                stamp(days=1),
            ),
        )

    # Made-up connections: 192.0.2.x is set aside for examples and never reaches
    # a real device; the keys are just letters. IGDB pictures stay off, so no
    # page downloads a cover.
    for key, value in {
        "conn.arcadarr.url": "http://192.0.2.50:6502",
        "conn.arcadarr.api_key": "madeupkeyforthedemoonlyaaaaaaaa01",
        "conn.requestarr.url": "http://192.0.2.50:7979",
        "conn.requestarr.api_key": "madeupkeyforthedemoonlyaaaaaaaa02",
        "conn.igdb.client_id": "madeupclientidforthedemo",
        "conn.igdb.client_secret": "madeupsecretforthedemo",
        "conn.contact": "https://example.org/contact",
        "igdb.pictures": "off",
    }.items():
        con.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
    con.execute(
        "UPDATE users SET requestarr_name=username WHERE username_key IN ('alex', 'sam')"
    )

    counts = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    for i, (source, numbers) in enumerate(
        (
            (
                "reference",
                {
                    "consoles": counts("consoles"),
                    "companies": counts("companies"),
                    "series": counts("series"),
                },
            ),
            ("games", {"games": counts("games"), "versions": counts("game_versions")}),
            ("library", {"owned": 9, "wanted": 3}),
            ("igdb", {"matched": counts("igdb_matches")}),
        )
    ):
        con.execute(
            "INSERT INTO load_runs (source, started_at, finished_at, ok, counts) VALUES (?, ?, ?, 1, ?)",
            (
                source,
                stamp(hours=8 - i),
                stamp(hours=8 - i, minutes=-4),
                json.dumps(numbers),
            ),
        )

    console = con.execute(
        "SELECT console_id FROM games WHERE id=?", (nes[0],)
    ).fetchone()[0]
    for gid, status in [(g, "owned") for g in nes[0:3] + nes[12:17]] + [
        (g, "wanted") for g in nes[17:20]
    ]:
        con.execute(
            "INSERT INTO server_games (game_id, console_id, status) VALUES (?, ?, ?)",
            (gid, console, status),
        )

    for hours, user, who, action, target_user, target in (
        (52, "alex", "Alex", "setup.admin", None, None),
        (50, "alex", "Alex", "user.add", "sam", "Sam"),
        (49, "alex", "Alex", "user.add", "riley", "Riley"),
        (30, "alex", "Alex", "connection.save", None, "Arcadarr"),
        (29, "alex", "Alex", "connection.save", None, "Requestarr"),
        (
            26,
            "alex",
            "Alex",
            "backup.make",
            None,
            "vault-"
            + (NOW - timedelta(hours=26)).strftime("%Y%m%d-%H%M%S")
            + "-manual.zip",
        ),
        (20, "sam", "Sam", "account.import", None, "9"),
        (6, "alex", "Alex", "user.turn_off", "riley", "Riley"),
        (2, "alex", "Alex", "account.import", None, "10"),
    ):
        con.execute(
            "INSERT INTO events (at, user_id, who, action, target_user_id, target) VALUES (?, ?, ?, ?, ?, ?)",
            (
                stamp(hours=hours),
                ids[user],
                who,
                action,
                ids.get(target_user) if target_user else None,
                target,
            ),
        )

    # Plain colored stand-ins for console photos and company logos.
    folder = data / "pictures" / "demo"
    folder.mkdir(parents=True, exist_ok=True)
    for n, (slug,) in enumerate(
        con.execute("SELECT slug FROM consoles ORDER BY id").fetchall()
    ):
        rgb = (50 + (n * 41) % 170, 60 + (n * 67) % 150, 80 + (n * 29) % 140)
        (folder / f"{slug}.png").write_bytes(png(480, 300, rgb))
        cur = con.execute(
            "INSERT INTO pictures (commons_file, page_url, artist, license, license_url, path, fetched_at)"
            " VALUES (?, ?, 'Made-up photographer', 'CC BY-SA 4.0', 'https://creativecommons.org/licenses/by-sa/4.0/', ?, ?)",
            (
                f"Made-up {slug}.png",
                "https://commons.wikimedia.org/wiki/File:Example.jpg",
                f"demo/{slug}.png",
                stamp(hours=8),
            ),
        )
        con.execute(
            "UPDATE consoles SET picture_id=? WHERE slug=?", (cur.lastrowid, slug)
        )
    for n, (slug,) in enumerate(
        con.execute("SELECT slug FROM companies ORDER BY id").fetchall()
    ):
        (folder / f"logo-{slug}.png").write_bytes(
            png(400, 160, ((200 - n * 60) % 256, 80, (60 + n * 90) % 256))
        )
        cur = con.execute(
            "INSERT INTO pictures (commons_file, page_url, license, path, fetched_at)"
            " VALUES (?, 'https://commons.wikimedia.org/wiki/File:Example.jpg', 'Public domain', ?, ?)",
            (f"Made-up logo {slug}.png", f"demo/logo-{slug}.png", stamp(hours=8)),
        )
        con.execute(
            "UPDATE companies SET logo_id=? WHERE slug=?", (cur.lastrowid, slug)
        )
    con.commit()


def hide_folder(app, data: Path) -> None:
    """Pages show where the data folder is (System > Backup, Status, Logs).
    In screenshots that must be /data, as in the Docker image, never this
    computer's folder (its path can hold a person's name)."""
    from starlette.responses import Response

    real = json.dumps(str(data))[1:-1]  # the folder as it is written inside JSON
    after = re.compile(
        r"/data((?:\\\\[^\"\\]+)+)"
    )  # /data\\backups\\x -> /data/backups/x

    @app.middleware("http")
    async def _hide(request, call_next):
        response = await call_next(request)
        kind = response.headers.get("content-type", "")
        if not request.url.path.startswith("/api/") or "json" not in kind:
            return response
        body = b"".join([chunk async for chunk in response.body_iterator]).decode(
            "utf-8"
        )
        body = body.replace(real, "/data")
        body = after.sub(lambda m: "/data" + m.group(1).replace("\\\\", "/"), body)
        headers = {
            k: v for k, v in response.headers.items() if k.lower() != "content-length"
        }
        return Response(body, status_code=response.status_code, headers=headers)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "data", type=Path, help="the demo's own data folder (made if missing)"
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        help="a The Vault database to copy the game catalog from",
    )
    parser.add_argument("--port", type=int, default=6810)
    parser.add_argument(
        "--as", dest="who", default="alex", choices=[p[0] for p in PEOPLE]
    )
    args = parser.parse_args()

    data = args.data.resolve()
    marker = data / "demo-made.txt"
    fresh = not marker.exists()
    if fresh and (data / "vault.db").exists():
        sys.exit(
            f"{data} has a database that isn't a finished demo. Use a new, empty folder."
        )
    if fresh and args.catalog is None:
        sys.exit(
            "A new demo needs --catalog <a vault.db> to copy the game catalog from."
        )
    if args.catalog is not None and args.catalog.resolve() == (data / "vault.db"):
        sys.exit("--catalog must be another database, not the demo's own.")
    data.mkdir(parents=True, exist_ok=True)
    os.environ["THEVAULT_DATA_DIR"] = str(data)
    os.environ["THEVAULT_HOST"] = "127.0.0.1"
    os.environ["THEVAULT_PORT"] = str(args.port)
    os.environ["THEVAULT_BACKGROUND_JOBS"] = "false"
    sys.path.insert(0, str(ROOT / "backend"))

    import uvicorn
    from sqlalchemy import select
    from thevault import auth, web_pages
    from thevault.api import auth as auth_api
    from thevault.db import init_db
    from thevault.main import create_app
    from thevault.models import User

    init_db()
    if fresh:
        # A URI connection, so the catalog can be attached read only.
        con = sqlite3.connect(f"file:{(data / 'vault.db').as_posix()}", uri=True)
        copy_catalog(con, args.catalog)
        seed(con, data)
        con.close()
        marker.write_bytes(b"Made by scripts/demo.py: made-up people only.\n")
        print(f"Made a demo in {data}.")

    def demo_user(request, db):
        return db.scalar(select(User).where(User.username_key == args.who))

    # Every visitor is the made-up person: there is no password to type.
    auth.user_from_request = demo_user
    auth_api.user_from_request = demo_user
    web_pages.user_from_request = demo_user

    app = create_app()
    hide_folder(app, data)
    print(
        f"The Vault demo, as {args.who}: http://127.0.0.1:{args.port}/  (Ctrl+C stops it)",
        flush=True,
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
