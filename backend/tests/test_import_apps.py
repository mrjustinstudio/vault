"""Bringing games over from LaunchBox (its own files) and RomM (its API),
through the same preview as a CSV file (services/importing.py)."""

from __future__ import annotations

import io
import json
import zipfile

import httpx
import pytest

from thevault import models
from thevault.db import SessionLocal
from thevault.sources import http as net

from .test_import import add_games, mine, ratings, save

LAUNCHBOX = """<?xml version="1.0" standalone="yes"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Games\\NES\\Super Mario Bros. (World).nes</ApplicationPath>
    <Completed>true</Completed>
    <Platform>Nintendo Entertainment System</Platform>
    <StarRatingFloat>4.5</StarRatingFloat>
    <StarRating>4</StarRating>
    <Title>Super Mario Bros.</Title>
    <PlayCount>12</PlayCount>
  </Game>
  <Game>
    <ApplicationPath>..\\Games\\Genesis\\Sonic.md</ApplicationPath>
    <Completed>false</Completed>
    <Platform>Sega Genesis</Platform>
    <StarRating>0</StarRating>
    <Title>Sonic the Hedgehog</Title>
    <PlayCount>3</PlayCount>
  </Game>
  <Game>
    <Platform>Nintendo Game Boy</Platform>
    <Title>Tetris</Title>
    <PlayCount>0</PlayCount>
  </Game>
  <Game>
    <Platform>Casio Loopy</Platform>
    <Title>Not Here</Title>
  </Game>
  <AdditionalApplication><Name>Manual</Name></AdditionalApplication>
</LaunchBox>
"""


def post(c, data: bytes, kind="application/octet-stream"):
    return c.post("/api/me/import/preview", content=data, headers={"Content-Type": kind})


def by_name(r) -> dict:
    return {row["name"]: row for row in r["rows"]}


def test_a_launchbox_platform_file(admin_client):
    add_games()
    r = post(admin_client, LAUNCHBOX.encode("utf-8"), "text/xml")
    assert r.status_code == 200, r.text
    rows = by_name(r.json())
    mario, sonic, tetris = rows["Super Mario Bros."], rows["Sonic the Hedgehog"], rows["Tetris"]
    assert (mario["state"], mario["mark"], mario["form"], mario["play"], mario["rating"]) == (
        "matched",
        "own",
        "file",
        "finished",
        90,
    )
    assert (sonic["state"], sonic["play"], sonic["rating"]) == ("matched", "played", None)
    assert (tetris["state"], tetris["form"], tetris["play"]) == ("matched", None, None)
    assert rows["Not Here"]["state"] == "not_found" and rows["Not Here"]["reason"] == "platform"
    assert save(admin_client, r.json()["rows"]).status_code == 200
    got = mine("Boss")
    assert got["marks"] == {"smb": "own", "sonic": "own", "tetris": "own"}
    assert got["plays"] == {"smb": "finished", "sonic": "played"}
    assert ratings("Boss") == {"smb": 90}


def test_a_zip_of_the_platforms_folder(admin_client):
    add_games()
    gb = LAUNCHBOX.replace("Nintendo Entertainment System", "Nintendo Game Boy")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Data/Platforms/Nintendo Entertainment System.xml", LAUNCHBOX)
        z.writestr("Data/Platforms/Nintendo Game Boy.xml", gb)
        z.writestr("Data/Playlists/Favorites.xml", "<LaunchBox><PlaylistGame/></LaunchBox>")
        z.writestr("Data/readme.txt", "not a game list")
    r = post(admin_client, buf.getvalue(), "application/zip")
    assert r.status_code == 200, r.text
    # Super Mario Bros. has no Game Boy game here.
    assert r.json()["counts"]["matched"] == 5


def test_launchbox_files_it_wont_read(admin_client):
    add_games()
    bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaaaaaa">]><LaunchBox><Game><Title>&a;</Title></Game></LaunchBox>'
    for body in (
        bomb.encode(),
        b"<LaunchBox><Game><Title>broken",
        b"<LaunchBox></LaunchBox>",
        b"PK\x03\x04 not a zip",
    ):
        r = post(admin_client, body)
        assert r.status_code == 400, body
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("notes.txt", "hello")
    assert post(admin_client, buf.getvalue()).status_code == 400


def test_a_zip_that_claims_to_be_small_isnt_unpacked_further(admin_client, monkeypatch):
    add_games()
    from thevault.services import importing

    monkeypatch.setattr(importing, "UNZIPPED_MAX_BYTES", 10_000)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Platforms/Big.xml", "<LaunchBox>" + " " * 50_000 + "</LaunchBox>")
    r = post(admin_client, buf.getvalue())
    assert r.status_code == 413
    assert "too big" in r.json()["detail"]


def romm_answer(offset: int) -> dict:
    roms = [
        {
            "name": "Super Mario Bros.",
            "fs_name": "Super Mario Bros. (World).nes",
            "platform_slug": "nes",
            "platform_display_name": "My NES",
            "igdb_id": 1001,
            "rom_user": {"status": "completed_100", "rating": 9, "now_playing": False, "backlogged": False},
        },
        {
            "name": "Sonic",  # a name nothing has; the IGDB id finds it
            "platform_slug": "genesis-slash-megadrive",
            "platform_display_name": "Sega Mega Drive/Genesis",
            "igdb_id": 1002,
            "rom_user": {"status": None, "rating": 0, "now_playing": True, "backlogged": False},
        },
        {
            "name": "Tetris",
            "platform_slug": "gb",
            "platform_display_name": "Game Boy",
            "igdb_id": None,
            "rom_user": {"status": "incomplete", "rating": 0, "now_playing": False, "backlogged": True},
        },
        {
            "name": "Final Fantasy VII",
            "platform_slug": "ps",
            "platform_display_name": "PlayStation",
            "rom_user": {"status": "retired", "rating": 3},
        },
    ]
    return {"items": roms[offset : offset + 2], "total": len(roms), "limit": 2, "offset": offset}


def fake_romm(monkeypatch, seen: list, answer=None):
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if answer:
            return answer(request)
        if request.headers.get("Authorization") != "Bearer rmm_" + "a" * 64:
            return httpx.Response(401, json={"detail": "no"})
        offset = int(request.url.params.get("offset", "0"))
        return httpx.Response(200, content=json.dumps(romm_answer(offset)).encode())

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handle))


def romm(c, token="rmm_" + "a" * 64, address="http://192.168.1.20:8080/"):
    return c.post("/api/me/import/romm", json={"address": address, "token": token})


def test_reading_romm(admin_client, monkeypatch):
    ids = add_games()
    with SessionLocal() as db:
        for slug, igdb in (("smb", 1001), ("sonic", 1002)):
            g = db.get(models.Game, ids[slug])
            db.add(models.IgdbGame(id=igdb, name=slug))
            db.flush()
            db.add(models.IgdbMatch(game_id=g.id, console_id=g.console_id, igdb_id=igdb, how="name"))
        db.commit()
    from thevault.services import importing

    monkeypatch.setattr(importing, "ROMM_PAGE", 2)
    seen: list[httpx.Request] = []
    fake_romm(monkeypatch, seen)
    r = romm(admin_client)
    assert r.status_code == 200, r.text
    assert [q.url.path for q in seen] == ["/api/roms", "/api/roms"]
    assert [q.url.params["offset"] for q in seen] == ["0", "2"]
    rows = by_name(r.json())
    assert (rows["Super Mario Bros."]["play"], rows["Super Mario Bros."]["rating"]) == ("finished", 90)
    assert rows["Sonic"]["state"] == "matched" and rows["Sonic"]["games"] == [ids["sonic"]]
    assert rows["Sonic"]["play"] == "playing"
    assert (rows["Tetris"]["play"], rows["Tetris"]["said"]) == (None, "incomplete")
    assert (rows["Final Fantasy VII"]["play"], rows["Final Fantasy VII"]["rating"]) == ("dropped", 30)
    assert all(row["mark"] == "own" and row["form"] == "file" for row in r.json()["rows"])


def test_romm_problems_say_why_and_the_token_goes_nowhere_else(admin_client, monkeypatch):
    add_games()
    seen: list[httpx.Request] = []
    fake_romm(monkeypatch, seen)
    r = romm(admin_client, token="rmm_" + "b" * 64)
    assert r.status_code == 400 and "token" in r.json()["detail"]
    assert romm(admin_client, address="ftp://nas/").status_code == 422
    assert romm(admin_client, token="has spaces in it").status_code == 422

    seen.clear()
    fake_romm(
        monkeypatch,
        seen,
        lambda q: httpx.Response(302, headers={"Location": "http://elsewhere.example/api/roms"}),
    )
    r = romm(admin_client)
    assert r.status_code == 400
    assert [q.url.host for q in seen] == ["192.168.1.20"]

    fake_romm(monkeypatch, seen, lambda q: httpx.Response(200, text="<html>a router page</html>"))
    assert "not like RomM" in romm(admin_client).json()["detail"]

    def down(q):
        raise httpx.ConnectError("refused")

    fake_romm(monkeypatch, seen, down)
    assert "Couldn't reach RomM" in romm(admin_client).json()["detail"]


def test_only_admins_read_a_romm_and_slow_ones_are_given_up(admin_client, app, monkeypatch):
    from thevault.services import importing

    from .conftest import make_user, sign_in

    add_games()
    seen: list[httpx.Request] = []
    fake_romm(monkeypatch, seen)
    make_user(admin_client, "kid", "kid password 12345", must_change_password=False)
    kid = sign_in(app, "kid", "kid password 12345")
    assert romm(kid).status_code == 403
    assert seen == []
    monkeypatch.setattr(importing, "ROMM_DEADLINE", -1.0)
    r = romm(admin_client)
    assert r.status_code == 400 and "too long" in r.json()["detail"]


def test_launchbox_files_in_utf16_are_refused(admin_client):
    add_games()
    body = LAUNCHBOX.replace(
        '<?xml version="1.0" standalone="yes"?>', '<?xml version="1.0" encoding="utf-16"?>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Platforms/NES.xml", body.encode("utf-16"))
    assert post(admin_client, buf.getvalue()).status_code == 400


def test_a_small_zip_cant_use_up_the_servers_memory(monkeypatch):
    """Only the game being read is kept: 12 MB of other elements costs next
    to nothing, and past the element or depth limit the file is refused."""
    import tracemalloc

    import pytest

    from thevault.services import importing

    filler = (
        b"<LaunchBox>"
        + b"<a/>" * 3_000_000
        + b"<Game><Title>Tetris</Title><Platform>Nintendo Game Boy</Platform></Game></LaunchBox>"
    )
    tracemalloc.start()
    try:
        rows = importing.read_launchbox([filler])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert [r.name for r in rows] == ["Tetris"]
    assert peak < 4 * 1024 * 1024, peak  # was about 20 times the file (243 MB for 12 MB)
    monkeypatch.setattr(importing, "MAX_ELEMENTS", 1000)
    with pytest.raises(importing.ListError):
        importing.read_launchbox([filler])
    deep = b"<LaunchBox>" + b"<a>" * 100 + b"</a>" * 100 + b"</LaunchBox>"
    with pytest.raises(importing.ListError):
        importing.read_launchbox([deep])


def test_odd_values_in_launchbox_and_romm_give_no_500(admin_client, monkeypatch):
    add_games()
    odd = LAUNCHBOX.replace("<PlayCount>12</PlayCount>", "<PlayCount>²</PlayCount>").replace(
        "<PlayCount>3</PlayCount>", "<PlayCount>" + "9" * 5000 + "</PlayCount>"
    )
    r = post(admin_client, odd.encode())
    assert r.status_code == 200, r.text
    assert by_name(r.json())["Sonic the Hedgehog"]["play"] is None

    def status_as_a_list(request):
        rom = {"name": "Tetris", "platform_slug": "gb", "rom_user": {"status": ["finished"], "rating": 8}}
        return httpx.Response(200, json={"items": [rom], "total": 1})

    fake_romm(monkeypatch, [], status_as_a_list)
    r = romm(admin_client)
    assert r.status_code == 200, r.text
    # The odd status is left out; the rating still counts (rated means played).
    assert (r.json()["rows"][0]["play"], r.json()["rows"][0]["rating"]) == ("played", 80)

    # Nested far deeper than RomM's answers: Python 3.13 can't read it, and
    # 3.15 reads it as lists, which aren't games. Either way it isn't RomM.
    deep = b'{"items": ' + b"[" * 100_000 + b"]" * 100_000 + b"}"
    fake_romm(monkeypatch, [], lambda request: httpx.Response(200, content=deep))
    r = romm(admin_client)
    assert r.status_code == 400 and "not like RomM" in r.json()["detail"]

    # Items that aren't games (objects) aren't RomM, on any Python.
    for items in ([[]], [{"name": "Tetris", "platform_slug": "gb"}, "Tetris"], [None]):
        answer = {"items": items, "total": len(items)}
        fake_romm(monkeypatch, [], lambda request, answer=answer: httpx.Response(200, json=answer))
        r = romm(admin_client)
        assert r.status_code == 400 and "not like RomM" in r.json()["detail"], items


def test_the_parser_itself_refuses_a_doctype(monkeypatch):
    """Even if the byte search missed one (another encoding), expat's own
    handlers refuse a DOCTYPE or an entity."""
    import re

    import pytest

    from thevault.services import importing

    monkeypatch.setattr(importing, "_DOCTYPE", re.compile(rb"(?!x)x"))
    laughs = (
        b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
        b"<LaunchBox><Game><Title>&b;</Title><Platform>Nintendo Game Boy</Platform></Game></LaunchBox>"
    )
    with pytest.raises(importing.ListError):
        importing.read_launchbox([laughs])


def test_one_list_is_read_at_a_time(admin_client):
    from thevault.api import imports

    add_games()
    assert imports._reading.acquire(blocking=False)
    try:
        r = post(admin_client, LAUNCHBOX.encode())
        assert r.status_code == 409 and "Another list" in r.json()["detail"]
        assert romm(admin_client).status_code == 409
    finally:
        imports._reading.release()
    assert post(admin_client, LAUNCHBOX.encode()).status_code == 200


def _own_memory() -> int | None:
    """This process's memory in use now (expat's C memory included, which
    tracemalloc doesn't see), or None where it can't be read."""
    import ctypes
    import os
    import sys

    if sys.platform == "win32":

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        c = Counters()
        c.cb = ctypes.sizeof(c)
        psapi, kernel = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return None
        return c.PagefileUsage  # private bytes: what this process allocated
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return None


def _made_up(head: bytes, piece, count: int, most: list):
    """A file given a piece at a time, as an upload is, never whole. The
    memory in use is noted in `most` as it's read: the parser lets go of
    what it holds when it's done, so afterwards is too late."""
    yield head
    batch = []
    for i in range(count):
        batch.append(piece(i))
        if len(batch) == 4096:
            most.append(_own_memory())
            yield b"".join(batch)
            batch = []
    yield b"".join(batch)


SHAPES = {
    # 7.9 million different empty tags (74 MB unzipped): was +1.5 GB.
    "different tag names": (b"<LaunchBox>", lambda i: b"<a%d/>" % i, 7_900_000),
    # 2 million different fields in one game: was +441 MB.
    "fields in one game": (b"<LaunchBox><Game>", lambda i: b"<f%d>x</f%d>" % (i, i), 2_000_000),
    # The same field 2 million times in one game.
    "one field over and over": (b"<LaunchBox><Game>", lambda i: b"<Notes>x</Notes>", 2_000_000),
    # 2 million tags, each with a different attribute name: was +262 MB.
    "different attribute names": (b"<LaunchBox>", lambda i: b'<a x%d="1"/>' % i, 2_000_000),
    # One tag holding a 57 MB attribute value: was +171 MB.
    "one giant tag": (b'<LaunchBox><Game Title="', lambda i: b"x" * 1024, 57_000),
    # The same as a comment, which no tag handler ever sees.
    "one giant comment": (b"<LaunchBox><!--", lambda i: b"x" * 1024, 57_000),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_made_up_names_and_giant_pieces_are_refused_before_they_use_memory(shape):
    from thevault.services import importing

    before = _own_memory()
    if before is None:
        pytest.skip("this system doesn't say how much memory a process uses")
    most = [before]
    with pytest.raises(importing.ListError):
        importing._LaunchBox().read(_made_up(*SHAPES[shape], most), limit=1 << 34)
    grew = max(most) - before
    assert grew < 48 * 1024 * 1024, f"{shape}: {grew / 1048576:.0f} MB"


def test_a_zip_of_several_files_counts_names_for_each_file():
    from thevault.services import importing

    many = "".join(f"<s{i}>x</s{i}>" for i in range(1500))
    settings = f"<LaunchBox><Settings>{many}</Settings></LaunchBox>".encode()
    game = b"<LaunchBox><Game><Title>Tetris</Title><Platform>Nintendo Game Boy</Platform></Game></LaunchBox>"
    rows = importing.read_launchbox([settings, settings.replace(b"<s", b"<t").replace(b"</s", b"</t"), game])
    assert [r.name for r in rows] == ["Tetris"]


def test_a_real_looking_file_with_long_notes_and_comments_still_reads():
    from thevault.services import importing

    notes = "A long note. " * 40_000  # about 500 KB, handed over as it comes
    body = (
        '<?xml version="1.0" standalone="yes"?>\n<!-- written by LaunchBox -->\n<LaunchBox>'
        + "".join(
            f"<Game><Title>Game {i}</Title><Platform>Nintendo Game Boy</Platform><Notes>{notes if i == 0 else ''}</Notes></Game>"
            for i in range(3)
        )
        + "</LaunchBox>"
    ).encode()
    rows = importing.read_launchbox([body])
    assert [r.name for r in rows] == ["Game 0", "Game 1", "Game 2"]


def test_ids_are_looked_up_in_pieces_sqlite_takes():
    from thevault.services import importing

    pieces = importing.chunks(range(70_000))
    assert max(len(p) for p in pieces) <= 32_766 and sum(len(p) for p in pieces) == 70_000


def test_json_depth_reads_brackets_not_strings():
    import time

    from thevault.services.importing import json_depth

    assert json_depth(b"") == 0 and json_depth(b"7") == 0
    assert json_depth(b"[[]]") == 2
    assert json_depth(b'{"a": "[[[[", "b": [1, {"c": "x\\"]"}]}') == 3
    assert json_depth(b'{"items": ' + b"[" * 100_000 + b"]" * 100_000 + b"}") == 100_001
    # A string left open, full of escaped quotes, is gone through once.
    started = time.monotonic()
    assert json_depth(b'["' + b'\\"' * 2_000_000) == 1
    assert time.monotonic() - started < 5


def test_a_romm_page_nested_past_64_is_turned_down_before_it_is_read(admin_client, monkeypatch):
    from thevault.services import importing

    add_games()
    read = []
    real = importing.json.loads
    # Only RomM's pages count (json.loads also reads the test's own request and answer).
    monkeypatch.setattr(
        importing.json,
        "loads",
        lambda body, **kw: (
            (b'"items"' in body and read.append(1)) or real(body, **kw)
            if isinstance(body, bytes)
            else real(body, **kw)
        ),
    )
    rom = {"name": "Tetris", "platform_slug": "gb", "rom_user": {"status": "finished"}}

    def page(lists):
        value = 0
        for _ in range(lists):
            value = [value]
        return {"items": [{**rom, "x": value}], "total": 1}

    deep, ok = page(62), page(61)
    assert importing.json_depth(json.dumps(deep).encode()) == 65
    assert importing.json_depth(json.dumps(ok).encode()) == 64
    fake_romm(monkeypatch, [], lambda request: httpx.Response(200, json=deep))
    r = romm(admin_client)
    assert r.status_code == 400 and "not like RomM" in r.json()["detail"]
    assert read == []
    # 64 deep is still read.
    fake_romm(monkeypatch, [], lambda request: httpx.Response(200, json=ok))
    r = romm(admin_client)
    assert r.status_code == 200, r.text
