import threading
import time
from datetime import timedelta

from sqlalchemy import select

from thevault.catalog.consoles import BY_SLUG, CONSOLES
from thevault.config import settings
from thevault.db import BUSY_SECONDS, SessionLocal, engine
from thevault.models import Company, Console, LoadRun, Picture, Series, utcnow
from thevault.services import reference, runner
from thevault.sources import http as net
from thevault.sources import wikidata

from .conftest import client_for, make_user, sign_in
from .fake_wiki import JPEG


def load(admin) -> dict:
    r = admin.post("/api/data/reference/refresh")
    assert r.status_code == 202, r.text
    return r.json()["run"]


def console(slug: str) -> Console:
    with SessionLocal() as db:
        return db.scalar(select(Console).where(Console.slug == slug))


def test_the_console_list_is_sound():
    assert len(BY_SLUG) == len(CONSOLES)
    # Consoles found through their article need their own; a pinned qid may share one.
    looked_up = [c.wikipedia for c in CONSOLES if not c.qid]
    assert len(set(looked_up)) == len(looked_up)
    for c in CONSOLES:
        assert c.kind in {"home", "handheld", "hybrid", "add-on"}, c.slug
        assert 1 <= c.generation <= 9, c.slug
        assert c.qid is None or (c.qid[0] == "Q" and c.qid[1:].isdigit()), c.slug


def test_nothing_loads_until_an_admin_asks(admin_client):
    status = admin_client.get("/api/data/status").json()
    assert status["reference"] == {"running": False, "last": None, "last_ok": None}
    assert status["totals"] == {
        "consoles": 0,
        "companies": 0,
        "series": 0,
        "pictures": 0,
        "games": 0,
        "versions": 0,
        "with_details": 0,
        "on_server": 0,
    }
    assert status["refresh_days"] == 7 and status["contact_set"] is True
    assert runner.due("reference") is False


def test_no_load_without_a_contact_for_wikimedia(admin_client, wiki, monkeypatch):
    monkeypatch.setattr(settings, "contact", None)
    assert admin_client.get("/api/data/status").json()["contact_set"] is False
    r = admin_client.post("/api/data/reference/refresh")
    assert r.status_code == 409 and r.json()["detail"] == reference.NO_CONTACT
    # The loader itself refuses too (the weekly refresh calls it directly).
    with SessionLocal() as db:
        row = db.get(LoadRun, reference.run())
        assert row.ok is False and row.error == reference.NO_CONTACT
    assert sum(wiki.calls.values()) == 0


def test_a_full_load(admin_client, wiki):
    run = load(admin_client)
    assert run["ok"] is True and run["stage"] == "Done" and run["error"] is None
    assert run["started_at"].endswith("+00:00") and run["finished_at"].endswith("+00:00")
    assert run["counts"] == {
        "consoles": len(CONSOLES),
        "found_on_wikidata": 5 + sum(1 for c in CONSOLES if c.qid),  # pinned ones count
        "with_photo": 2,
        "with_history": 3,
        "companies": 3,
        "series": 2,
    }
    assert any(p.startswith("Not found on Wikidata: ") for p in run["problems"])
    assert "Photo for Super Nintendo Entertainment System isn't on Commons: " in "\n".join(run["problems"])

    nes = console("nes")
    assert nes.wikidata_id == "Q172742"
    assert nes.maker_name == "Nintendo" and nes.maker_id is not None
    # Wikidata gives Europe to the month; the built-in launch-day table has the day.
    assert (nes.released, nes.released_na, nes.released_eu) == ("1983-07-15", "1985-10-18", "1986-09-01")
    assert nes.discontinued == "2003-09-25" and nes.units_sold == 61_910_000
    assert nes.followed_by_qid == "Q183259"
    assert nes.intro == "The Nintendo Entertainment System is an 8-bit home console."
    assert nes.picture_id is not None
    # Facts the catalog gives stay when Wikidata has nothing.
    assert console("md").intro == "The Sega Genesis is a 16-bit home console."
    assert console("md").maker_name == "Sega" and console("md").wikidata_id is None
    # Wikidata gives only the year; the launch-day table has the Japanese day.
    assert console("gb").released == "1989-04-21"
    assert console("ps1").maker_name == "Sony Interactive Entertainment"
    assert console("snes").picture_id is None

    with SessionLocal() as db:
        ff = db.scalar(select(Series).where(Series.slug == "final-fantasy"))
        square = db.scalar(select(Company).where(Company.wikidata_id == "Q1132"))
        assert ff.developer_id == square.id and ff.publisher_id is None
        nintendo = db.scalar(select(Company).where(Company.slug == "nintendo"))
        assert nintendo.country == "Japan" and nintendo.founded == "1889-09-23"
        logo = db.get(Picture, nintendo.logo_id)
        assert logo.artist == "Nintendo & friends" and logo.license == "PD-textlogo"
        assert logo.path.endswith(".png")

    status = admin_client.get("/api/data/status").json()
    assert status["totals"] == {
        "consoles": len(CONSOLES),
        "companies": 3,
        "series": 2,
        "pictures": 3,
        "games": 0,
        "versions": 0,
        "with_details": 0,
        "on_server": 0,
    }
    assert status["reference"]["last"]["id"] == status["reference"]["last_ok"]["id"] == run["id"]


def test_pictures_are_served_to_signed_in_people_only(app, admin_client, wiki):
    load(admin_client)
    picture_id = console("nes").picture_id
    r = admin_client.get(f"/api/pictures/{picture_id}")
    assert r.status_code == 200 and r.content == JPEG
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "private, max-age=604800"
    assert client_for(app).get(f"/api/pictures/{picture_id}").status_code == 401
    assert admin_client.get("/api/pictures/9999").status_code == 404


def test_pictures_outside_the_folder_are_refused(admin_client):
    (reference.picture_dir().parent / "secret.txt").write_text("no")
    with SessionLocal() as db:
        db.add(Picture(commons_file="Sneaky.jpg", path="../secret.txt"))
        db.add(Picture(commons_file="Never fetched.jpg"))
        db.commit()
        ids = [p.id for p in db.scalars(select(Picture))]
    for picture_id in ids:
        assert admin_client.get(f"/api/pictures/{picture_id}").status_code == 404


def test_a_second_load_reuses_the_saved_pictures(admin_client, wiki):
    first = load(admin_client)
    assert wiki.calls["upload.wikimedia.org"] == 3
    second = load(admin_client)
    assert second["ok"] is True and second["counts"] == first["counts"]
    assert wiki.calls["upload.wikimedia.org"] == 3
    with SessionLocal() as db:
        assert len(db.scalars(select(Company)).all()) == 3
        assert len(db.scalars(select(Picture)).all()) == 3
    assert runner.due("reference") is False


def test_a_history_wikipedia_no_longer_gives_is_dropped(admin_client, wiki):
    """Found on the live server: an older load gave TurboGrafx-CD the
    TurboGrafx-16 history. Its article is now only a section of that one, so
    a new load must clear the old text instead of keeping it."""
    load(admin_client)
    with SessionLocal() as db:
        db.scalar(select(Console).where(Console.slug == "a2600")).intro = "Someone else's history."
        db.commit()
    assert load(admin_client)["ok"] is True
    assert console("a2600").intro is None
    assert console("nes").intro == "The Nintendo Entertainment System is an 8-bit home console."


def test_consoles_dropped_from_the_catalog_are_removed(admin_client, wiki):
    with SessionLocal() as db:
        db.add(
            Console(
                slug="toaster", name="Toaster", short_name="T", kind="home", generation=1, maker_name="Acme"
            )
        )
        db.commit()
    load(admin_client)
    assert console("toaster") is None
    assert console("nes") is not None


def test_a_broken_picture_is_noted_and_the_load_goes_on(admin_client, wiki):
    wiki.upload_type = "text/html"
    run = load(admin_client)
    assert run["ok"] is True and run["counts"]["with_photo"] == 2
    assert "Picture NES-Console-Set.jpg: not a usable picture (text/html)" in run["problems"]
    assert admin_client.get("/api/data/status").json()["totals"]["pictures"] == 0
    # The next load tries the picture again.
    wiki.upload_type = None
    load(admin_client)
    assert admin_client.get("/api/data/status").json()["totals"]["pictures"] == 3


def test_a_busy_wikidata_is_waited_for(admin_client, wiki, monkeypatch):
    waits = []
    monkeypatch.setattr(net, "sleep", waits.append)
    wiki.sparql_status = [429]
    assert load(admin_client)["ok"] is True
    assert 2.0 in waits


def test_when_wikidata_is_down_nothing_changes(admin_client, wiki):
    load(admin_client)
    wiki.sparql_status = [500] * net.MAX_TRIES
    run = load(admin_client)
    assert run["ok"] is False and run["stage"] == "Stopped"
    assert run["error"] == f"query.wikidata.org answered 500 (tried {net.MAX_TRIES} times)"
    assert run["finished_at"] is not None
    status = admin_client.get("/api/data/status").json()
    assert status["totals"]["consoles"] == len(CONSOLES)
    assert status["reference"]["last"]["id"] == run["id"]
    assert status["reference"]["last_ok"]["id"] != run["id"]


def test_an_unexpected_error_is_recorded_without_details(admin_client, wiki, monkeypatch):
    def broken(http):
        raise ValueError("secret details")

    monkeypatch.setattr(wikidata, "game_series", broken)
    run = load(admin_client)
    assert run["ok"] is False and run["error"] == "Unexpected error: ValueError"
    assert console("nes") is None


def test_only_admins_see_or_start_loads(app, admin_client):
    make_user(admin_client, "kid", "first password 1", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/data/status").status_code == 403
    assert kid.post("/api/data/reference/refresh").status_code == 403
    assert client_for(app).get("/api/data/status").status_code == 401
    assert admin_client.post("/api/data/everything/refresh").status_code == 422


def test_one_load_at_a_time(admin_client, monkeypatch):
    done = threading.Event()
    busy = threading.Thread(target=done.wait, daemon=True)
    busy.start()
    monkeypatch.setitem(runner._running, "reference", busy)
    try:
        assert admin_client.get("/api/data/status").json()["reference"]["running"] is True
        r = admin_client.post("/api/data/reference/refresh")
        assert r.status_code == 409 and r.json()["detail"] == "It's already running."
    finally:
        done.set()
        busy.join()


def test_different_loads_take_turns(monkeypatch):
    """Two loaders writing at once made SQLite give up ("database is locked")."""
    monkeypatch.setattr(runner, "SYNC", False)
    monkeypatch.setattr(runner, "_running", {})
    inside, let_go = threading.Event(), threading.Event()
    order: list[str] = []

    def slow(run_id):
        order.append("slow in")
        inside.set()
        let_go.wait(10)
        order.append("slow out")

    monkeypatch.setitem(runner.LOADERS, "reference", slow)
    monkeypatch.setitem(runner.LOADERS, "games", lambda run_id: order.append("quick"))
    try:
        runner.start("reference")
        assert inside.wait(10)
        second = runner.start("games")
        stage = None
        for _ in range(200):
            with SessionLocal() as db:
                stage = db.get(LoadRun, second).stage
            if stage == runner.WAITING:
                break
            time.sleep(0.05)
        assert stage == runner.WAITING
        assert order == ["slow in"] and runner.is_running("games")
    finally:
        let_go.set()
        for t in list(runner._running.values()):
            t.join(10)
    assert order == ["slow in", "slow out", "quick"]


def test_a_busy_database_is_waited_for():
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == BUSY_SECONDS * 1000


def test_a_restart_marks_unfinished_loads_as_stopped():
    with SessionLocal() as db:
        db.add(LoadRun(source="reference", stage="Reading console facts"))
        db.commit()
    runner.mark_interrupted()
    with SessionLocal() as db:
        row = db.scalar(select(LoadRun))
        assert row.ok is False and row.stage == "Stopped" and row.finished_at is not None
        assert row.error == "The app restarted during the run."


def _run(db, *, ok: bool, age: timedelta) -> None:
    when = utcnow() - age
    db.add(LoadRun(source="reference", ok=ok, started_at=when, finished_at=when, stage="Done"))
    db.commit()


def test_weekly_refresh_only_after_a_good_first_load():
    with SessionLocal() as db:
        _run(db, ok=False, age=timedelta(days=30))
    assert runner.due("reference") is False  # never loaded: an admin starts the first one
    with SessionLocal() as db:
        _run(db, ok=True, age=timedelta(days=3))
    assert runner.due("reference") is False
    with SessionLocal() as db:
        db.query(LoadRun).delete()
        _run(db, ok=True, age=timedelta(days=8))
    assert runner.due("reference") is True
    # A failed weekly try waits a day before the next.
    with SessionLocal() as db:
        _run(db, ok=False, age=timedelta(hours=2))
    assert runner.due("reference") is False


def test_pictures_come_only_from_wikimedia_and_never_too_big(admin_client, wiki, monkeypatch):
    """Part C: a picture's address is Wikimedia's picture server, and one
    that's too big is refused as it arrives."""
    from thevault.sources import commons

    from . import fake_wiki

    name = "NES-Console-Set.jpg"
    url, *rest = fake_wiki.FILES[name]
    monkeypatch.setitem(fake_wiki.FILES, name, ("https://elsewhere.example/nes.jpg", *rest))
    run = load(admin_client)
    assert f"Picture {name}: not on upload.wikimedia.org" in run["problems"]
    assert wiki.calls["elsewhere.example"] == 0

    monkeypatch.setitem(fake_wiki.FILES, name, (url, *rest))
    monkeypatch.setattr(commons, "MAX_BYTES", 10)
    run = load(admin_client)
    assert f"Picture {name}: upload.wikimedia.org sent a file that's too big" in run["problems"]
