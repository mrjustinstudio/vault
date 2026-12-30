"""The phone app's API (api/sync.py): the compact catalog, the server's games,
this person's marks and what changed since, and syncing marks made offline."""

import json
from datetime import UTC, datetime, timedelta

from thevault import models
from thevault.db import SessionLocal

from .conftest import client_for
from .test_apikeys import with_key
from .test_play import member, on_server
from .test_plays import add_games


def ids() -> dict[str, int]:
    with SessionLocal() as db:
        return {g.slug: g.id for g in db.query(models.Game).all()}


def when(**delta) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


def sync(c, *changes):
    r = c.post("/api/me/marks/sync", json={"changes": list(changes)})
    assert r.status_code == 200, r.text
    return r.json()


def marks_of(c, since=None) -> dict:
    r = c.get("/api/me/marks", params={"since": since} if since else {})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_compact_catalog_has_every_game_and_an_etag(admin_client):
    add_games()
    with SessionLocal() as db:
        nes = db.query(models.Console).filter_by(slug="nes").one()
        zelda = db.query(models.Game).filter_by(slug="zelda").one()
        zelda.title_jp = "Zelda no Densetsu"
        nes_id = nes.id
        # Left out, as search leaves them out.
        for key, extra in (("hidden", {"listed": False}), ("bootleg", {"unlicensed": True})):
            db.add(
                models.Game(
                    console_id=nes.id,
                    list_key=key,
                    slug=key,
                    title=key,
                    sort_title=key,
                    regions="",
                    source="nointro",
                    **extra,
                )
            )
        db.commit()
    r = admin_client.get("/api/catalog/compact", headers={"Accept-Encoding": "identity"})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, no-cache"
    body = r.json()
    assert body["fields"] == ["id", "console_id", "title", "variant", "regions", "other_titles"]
    assert body["consoles"] == [[nes_id, "nes", "Nintendo Entertainment System", "NES"]]
    games = {g[2]: g for g in body["games"]}
    assert set(games) == {"Tetris", "The Legend of Zelda", "Metroid"}
    assert games["The Legend of Zelda"][1:] == [
        nes_id,
        "The Legend of Zelda",
        None,
        ["na"],
        ["Zelda no Densetsu"],
    ]
    assert games["Tetris"][5] is None
    # The same list again: a short 304.
    etag = r.headers["etag"]
    again = admin_client.get("/api/catalog/compact", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.content == b""
    assert (
        admin_client.get("/api/catalog/compact", headers={"If-None-Match": f'W/{etag}, "x"'}).status_code
        == 304
    )


def test_the_compact_catalog_comes_compressed_and_changes_with_the_games(admin_client):
    add_games()
    first = admin_client.get("/api/catalog/compact", headers={"Accept-Encoding": "gzip"})
    assert first.headers["content-encoding"] == "gzip" and first.headers["vary"] == "Accept-Encoding"
    # httpx unpacks it; the bytes on the wire are gzip.
    assert len(first.json()["games"]) == 3
    with SessionLocal() as db:
        nes = db.query(models.Console).filter_by(slug="nes").one()
        db.add(
            models.Game(
                console_id=nes.id,
                list_key="kid",
                slug="kid",
                title="Kid Icarus",
                sort_title="kid icarus",
                regions="USA",
                in_na=True,
                source="nointro",
            )
        )
        db.commit()
    second = admin_client.get("/api/catalog/compact", headers={"If-None-Match": first.headers["etag"]})
    assert second.status_code == 200 and second.headers["etag"] != first.headers["etag"]
    assert len(second.json()["games"]) == 4
    # Refused gzip: plain JSON.
    plain = admin_client.get("/api/catalog/compact", headers={"Accept-Encoding": "gzip;q=0"})
    assert "content-encoding" not in plain.headers
    assert len(json.loads(plain.content)["games"]) == 4


def test_the_server_games_and_a_game_by_its_id(app, admin_client):
    add_games()
    on_server("tetris")
    c = member(app, admin_client)
    r = c.get("/api/server/games")
    assert r.json() == {"games": [[ids()["tetris"], "owned"]]}
    assert c.get("/api/server/games", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    found = c.get(f"/api/games/{ids()['zelda']}").json()
    assert found["path"] == "/consoles/nes/games/zelda" and (found["console"], found["slug"]) == (
        "nes",
        "zelda",
    )
    assert c.get("/api/games/999999").status_code == 404
    assert c.get("/api/games/0").status_code == 422


def test_my_marks_and_what_changed_since(app, admin_client):
    add_games()
    c = member(app, admin_client)
    g = ids()
    first = marks_of(c)
    assert (first["marks"], first["removed"]) == ([], [])
    c.put("/api/consoles/nes/games/tetris/mark", json={"mark": "own", "form": "shelf"})
    c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "want"})
    every = marks_of(c)
    assert [(m["game_id"], m["mark"], m["form"]) for m in every["marks"]] == [
        (g["tetris"], "own", "shelf"),
        (g["zelda"], "want", None),
    ]
    # Asked again at once, the minute's overlap gives them both again.
    assert len(marks_of(c, every["next"])["marks"]) == 2
    later = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    none = marks_of(c, later)
    assert (none["marks"], none["removed"]) == ([], [])
    # Taken off: listed as removed for a phone that asks what changed.
    c.put("/api/consoles/nes/games/zelda/mark", json={"mark": None})
    since = marks_of(c, (datetime.now(UTC) - timedelta(seconds=30)).isoformat())
    assert [r["game_id"] for r in since["removed"]] == [g["zelda"]]
    # Tetris was marked within those 30 seconds too.
    assert [m["game_id"] for m in since["marks"]] == [g["tetris"]]
    # Marked again: no longer removed.
    c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"})
    since = marks_of(c, (datetime.now(UTC) - timedelta(seconds=30)).isoformat())
    assert since["removed"] == []
    assert [(m["game_id"], m["mark"]) for m in since["marks"]] == [(g["tetris"], "own"), (g["zelda"], "own")]
    # Nobody else's marks.
    assert marks_of(admin_client)["marks"] == []


def test_the_last_change_made_wins(app, admin_client):
    add_games()
    c = member(app, admin_client)
    g = ids()
    c.put("/api/consoles/nes/games/tetris/mark", json={"mark": "own", "form": "file"})
    answer = sync(
        c,
        # Made on the phone before the change here: loses.
        {"game_id": g["tetris"], "mark": "want", "at": when(hours=-1)},
        # Nothing here yet: saved.
        {"game_id": g["zelda"], "mark": "own", "form": "shelf", "at": when(hours=-1)},
        # What it already is: same.
        {"game_id": g["metroid"], "mark": None, "at": when(hours=-1)},
        {"game_id": 999999, "mark": "own", "at": when(hours=-1)},
    )
    assert (answer["saved"], answer["same"], answer["unknown"]) == (1, 1, [999999])
    assert [(x["game_id"], x["mark"], x["form"]) for x in answer["lost"]] == [(g["tetris"], "own", "file")]
    mine = {m["game_id"]: (m["mark"], m["form"]) for m in marks_of(c)["marks"]}
    assert mine == {g["tetris"]: ("own", "file"), g["zelda"]: ("own", "shelf")}
    # Made after: wins, and a removal from the phone is a removal here.
    answer = sync(
        c,
        {"game_id": g["tetris"], "mark": "own", "form": "shelf", "at": when()},
        {"game_id": g["zelda"], "mark": None, "at": when()},
    )
    assert (answer["saved"], answer["lost"]) == (2, [])
    assert {m["game_id"]: m["form"] for m in marks_of(c)["marks"]} == {g["tetris"]: "shelf"}
    # An older change than that removal loses to it.
    lost = sync(c, {"game_id": g["zelda"], "mark": "want", "at": when(hours=-2)})["lost"]
    assert [(x["game_id"], x["mark"]) for x in lost] == [(g["zelda"], None)]


def test_the_same_game_twice_keeps_the_later_and_a_future_time_counts_as_now(app, admin_client):
    add_games()
    c = member(app, admin_client)
    g = ids()
    answer = sync(
        c,
        {"game_id": g["tetris"], "mark": "own", "at": when(minutes=-1)},
        {"game_id": g["tetris"], "mark": "want", "at": when(minutes=-5)},
    )
    assert answer["saved"] == 1
    assert [m["mark"] for m in marks_of(c)["marks"]] == ["own"]
    # A phone clock a day ahead: saved as now, so a change made here after it still wins.
    sync(c, {"game_id": g["zelda"], "mark": "want", "at": when(days=1)})
    with SessionLocal() as db:
        row = db.query(models.Mark).filter_by(game_id=g["zelda"]).one()
        assert row.changed_at.replace(tzinfo=UTC) <= datetime.now(UTC)
    c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"})
    lost = sync(c, {"game_id": g["zelda"], "mark": None, "at": when(minutes=-1)})["lost"]
    assert [x["mark"] for x in lost] == ["own"]


def test_sync_limits_and_api_keys(app, admin_client):
    add_games()
    g = ids()
    change = {"game_id": g["tetris"], "mark": "own", "at": when(minutes=-1)}
    nobody = client_for(app)
    assert admin_client.post("/api/me/marks/sync", json={"changes": [change] * 101}).status_code == 422
    assert (
        admin_client.post("/api/me/marks/sync", json={"changes": [{**change, "form": "box"}]}).status_code
        == 422
    )
    for path in ("/api/catalog/compact", "/api/server/games", f"/api/games/{g['tetris']}", "/api/me/marks"):
        assert nobody.get(path).status_code == 401, path
    assert nobody.post("/api/me/marks/sync", json={"changes": []}).status_code == 401
    key = admin_client.post("/api/api-keys", json={"name": "Phone"}).json()["key"]
    phone = with_key(app, key)
    assert phone.get("/api/catalog/compact").status_code == 200
    assert sync(phone, change)["saved"] == 1
    assert [m["mark"] for m in phone.get("/api/me/marks").json()["marks"]] == ["own"]


def test_a_list_brought_in_counts_as_a_change_now(app, admin_client):
    add_games()
    c = member(app, admin_client)
    g = ids()
    c.put("/api/consoles/nes/games/zelda/mark", json={"mark": "own"})
    c.put("/api/consoles/nes/games/zelda/mark", json={"mark": None})
    with SessionLocal() as db:
        assert db.get(
            models.MarkRemoval, (db.query(models.User).filter_by(username="kid").one().id, g["zelda"])
        )
    from thevault.services import importing

    with SessionLocal() as db:
        kid = db.query(models.User).filter_by(username="kid").one()
        importing.save(db, kid, [importing.Item(game_id=g["zelda"], mark="own", play=None, form="file")])
        assert db.query(models.MarkRemoval).count() == 0
    since = marks_of(c, (datetime.now(UTC) - timedelta(seconds=30)).isoformat())
    assert [(m["game_id"], m["form"]) for m in since["marks"]] == [(g["zelda"], "file")]
    assert since["removed"] == []


def test_times_at_the_calendars_edges(app, admin_client):
    """The calendar's first and last moments in far time zones fall off it in
    UTC. They are taken as its first or last moment, never a 500."""
    add_games()
    c = member(app, admin_client)
    g = ids()
    first, last = "0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-14:00"
    sync(c, {"game_id": g["tetris"], "mark": "own", "at": when(minutes=-1)})
    # A change from the calendar's first moment is older than any: it loses.
    r = c.post(
        "/api/me/marks/sync", json={"changes": [{"game_id": g["tetris"], "mark": "want", "at": first}]}
    )
    assert r.status_code == 200 and [x["mark"] for x in r.json()["lost"]] == ["own"]
    # One from its last moment counts as now: it wins.
    r = c.post("/api/me/marks/sync", json={"changes": [{"game_id": g["zelda"], "mark": "want", "at": last}]})
    assert r.status_code == 200 and r.json()["saved"] == 1
    for since, count in ((first, 2), (last, 0)):
        r = c.get("/api/me/marks", params={"since": since})
        assert r.status_code == 200, since
        assert len(r.json()["marks"]) == count
