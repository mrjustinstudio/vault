"""Console end dates: the hand-kept table (dates, corrections, still on
sale), a known date that stays when Wikidata stops giving one, and the
latest of several Wikidata dates."""

import re
from datetime import date
from types import SimpleNamespace

from sqlalchemy import select

from thevault.api import catalog
from thevault.api.catalog import NEWEST_GENERATION
from thevault.catalog import end_dates
from thevault.catalog.consoles import BY_SLUG
from thevault.db import SessionLocal
from thevault.models import Console
from thevault.services import reference
from thevault.sources import http as net
from thevault.sources import wikidata

from . import fake_wiki
from .fake_wiki import lit, uri

PERMALINK = re.compile(r"https://en\.wikipedia\.org/w/index\.php\?title=[^\s&/]+&oldid=\d+$")

# Every day the table has sent out, by console. When an entry's day changes,
# the old one must go in its `replaces`, so servers holding it get the new
# one: add the new day here too, and keep the old line.
SHIPPED = {
    "odyssey": ["1975"],
    "a2600": ["1992"],
    "intellivision": ["1990"],
    "nes": ["2003-09-25"],
    "famicom_fds": ["1993"],
    "sg1000": ["1985-10"],
    "sms": ["1996"],
    "pcengine": ["1994-12-16"],
    "md": ["1999"],
    "snes": ["2003-09-25"],
    "gbc": ["2003-03-31"],
    "wsc": ["2003"],
    "xbox360": ["2016-04-20"],
    "ps4": ["2024-03-28"],
    "wiiu": ["2017-01-31"],
}


def _whole(day: str) -> str:
    assert len(day) in (4, 7, 10), day
    return day + "-01-01"[len(day) - 4 :] if len(day) < 10 else day


def row(slug="nes", discontinued=None):
    return SimpleNamespace(slug=slug, discontinued=discontinued)


def stored(slug: str) -> str | None:
    with SessionLocal() as db:
        return db.scalar(select(Console.discontinued).where(Console.slug == slug))


def test_every_entry_is_a_real_console_with_a_dated_source():
    seen = set()
    for e in end_dates.ENDS:
        assert e.slug in BY_SLUG and e.slug not in seen, e
        seen.add(e.slug)
        # The newest generation counts as on sale already.
        assert BY_SLUG[e.slug].generation < NEWEST_GENERATION, e
        if e.day is None:
            assert e.replaces, e  # "not known" only ever takes listed dates away
        elif e.day != end_dates.ON_SALE:
            date.fromisoformat(_whole(e.day))
        for old in e.replaces:
            date.fromisoformat(_whole(old))
            assert old != e.day, e
        assert PERMALINK.match(e.wikipedia), e
        assert e.cited is None or e.cited.strip(), e
    # Left out on purpose: no plain date in their articles.
    assert {"pokemini", "pcecd"}.isdisjoint(seen)


def test_a_changed_day_replaces_the_one_that_went_out():
    for slug, days in SHIPPED.items():
        e = end_dates.BY_SLUG[slug]
        assert e.day == days[-1], f"{slug}: add {e.day!r} to SHIPPED, after the old one"
        for old in days[:-1]:
            assert old in e.replaces, f"{slug}: {old!r} went out; list it in replaces"
    dated = {e.slug for e in end_dates.ENDS if e.day and e.day != end_dates.ON_SALE}
    assert dated == set(SHIPPED), "a new dated entry goes in SHIPPED too"


def test_the_table_fills_only_a_missing_date():
    empty = row("md")
    assert end_dates.apply(empty) is True and empty.discontinued == "1999"
    assert end_dates.apply(empty) is False  # safe to run again
    known = row("md", "1998-03")
    assert end_dates.apply(known) is False and known.discontinued == "1998-03"
    other = row("gb")
    assert end_dates.apply(other) is False and other.discontinued is None


def test_a_correction_replaces_only_the_dates_it_lists(monkeypatch):
    fixed = end_dates.End(
        "md", "1998", "https://en.wikipedia.org/w/index.php?title=X&oldid=1", replaces=("1999",)
    )
    gone = end_dates.End(
        "gb", None, "https://en.wikipedia.org/w/index.php?title=X&oldid=1", replaces=("2001",)
    )
    monkeypatch.setattr(end_dates, "BY_SLUG", {**end_dates.BY_SLUG, "md": fixed, "gb": gone})
    old = row("md", "1999")  # the day the table sent out before
    assert end_dates.apply(old) is True and old.discontinued == "1998"
    own = row("md", "1998-07")  # Wikidata's own, not listed: it stays
    assert end_dates.apply(own) is False and own.discontinued == "1998-07"
    wrong = row("gb", "2001")  # a wrong date with nothing known to put in its place
    assert end_dates.apply(wrong) is True and wrong.discontinued is None
    assert end_dates.apply(row("gb")) is False


def test_the_wii_u_correction_wins_only_over_wikidata_s_wrong_year():
    wikidata_says = row("wiiu", "2018")
    assert end_dates.apply(wikidata_says) is True and wikidata_says.discontinued == "2017-01-31"
    later = row("wiiu", "2017")  # Wikidata changed its mind: its date wins
    assert end_dates.apply(later) is False and later.discontinued == "2017"


def test_the_switch_is_on_sale_until_an_end_date_is_known():
    switch = row("switch")
    assert end_dates.apply(switch) is False and switch.discontinued is None
    assert end_dates.still_on_sale("switch") and not end_dates.still_on_sale("nes")

    def console(slug, released, generation, discontinued=None, after=None, qid=None):
        return SimpleNamespace(
            slug=slug,
            released=released,
            generation=generation,
            discontinued=discontinued,
            followed_by_qid=after,
            wikidata_id=qid,
        )

    now = catalog.this_year()
    two = console("switch2", "2025-06-05", 9, qid="Q2")
    on_sale = catalog.spans([console("switch", "2017-03-03", 8, after="Q2"), two])["switch"]
    assert (on_sale.start, on_sale.end, on_sale.end_status) == (2017, now, "on_sale")
    # Without the mark, the bar would stop at the Switch 2 as a guess.
    assert catalog.spans([console("wiiu", "2012-11-18", 8, after="Q2"), two])["wiiu"].end_status == "unknown"
    # A real end date wins over the mark.
    ended = catalog.spans([console("switch", "2017-03-03", 8, discontinued="2031")])["switch"]
    assert (ended.end, ended.end_status) == (2031, "ended")


def test_a_load_keeps_a_known_end_date_and_fills_the_rest(admin_client, wiki, monkeypatch):
    assert admin_client.post("/api/data/reference/refresh").json()["run"]["ok"] is True
    # Wikidata's date for the NES, and the table's for the Genesis (not found there).
    assert stored("nes") == "2003-09-25"
    assert stored("md") == "1999"
    # A date known before (as if Wikidata once gave it), and now Wikidata gives none.
    with SessionLocal() as db:
        db.scalar(select(Console).where(Console.slug == "nes")).discontinued = "1995-08-14"
        db.commit()
    monkeypatch.setattr(fake_wiki, "FACT_ROWS", [r for r in fake_wiki.FACT_ROWS if "disc" not in r])
    assert admin_client.post("/api/data/reference/refresh").json()["run"]["ok"] is True
    assert stored("nes") == "1995-08-14"  # kept: not wiped, not replaced by the table
    nes = admin_client.get("/api/consoles").json()["consoles"]
    assert next(c for c in nes if c["slug"] == "nes")["end_status"] == "ended"


def test_the_table_goes_on_at_the_start_without_a_wikidata_reading(admin_client):
    # Nothing loaded from Wikidata yet: the console rows come from the seed.
    with SessionLocal() as db:
        reference.seed_consoles(db)
        db.commit()
    assert stored("md") is None
    with SessionLocal() as db:
        assert reference.fix_launch_days(db) >= 1
    assert stored("md") == "1999" and stored("ps5") is None
    with SessionLocal() as db:
        assert reference.fix_launch_days(db) == 0  # nothing left to change


def test_several_wikidata_end_dates_give_the_latest(wiki, monkeypatch):
    nes = "Q172742"
    rows = [r for r in fake_wiki.FACT_ROWS if "disc" not in r] + [
        {"item": uri(nes), "disc": lit("1995-08-14T00:00:00Z"), "discPrec": lit(11)},
        {"item": uri(nes), "disc": lit("2003-01-01T00:00:00Z"), "discPrec": lit(9)},
        {"item": uri(nes), "disc": lit("2003-09-25T00:00:00Z"), "discPrec": lit(11)},
        {"item": uri(nes), "disc": lit("1990-01-01T00:00:00Z"), "discPrec": lit(9)},
    ]
    monkeypatch.setattr(fake_wiki, "FACT_ROWS", rows)
    with net.client() as http:
        assert wikidata.console_facts(http, [nes])[nes].discontinued == "2003-09-25"
    assert wikidata._later("2003", "2003-09-25") == "2003-09-25"
    assert wikidata._later("2004", "2003-09-25") == "2004"
    assert wikidata._later(None, "1990") == "1990" and wikidata._later("1990", None) == "1990"
