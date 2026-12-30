"""The built-in launch-day table: what it holds, and how it goes on top of
Wikidata's days."""

import re
from datetime import date
from types import SimpleNamespace

import pytest

from thevault.catalog import launch_days
from thevault.catalog.consoles import BY_SLUG
from thevault.catalog.launch_days import NEVER, Day

DAYS, FIXES = launch_days._table()
WIKIPEDIA = re.compile(r"https://en\.wikipedia\.org/wiki/[^\s/]+$")


def _whole(day: str) -> str:
    """A day, a month (YYYY-MM) or a year, as its first day."""
    assert len(day) in (4, 7, 10), day
    return day + "-01-01"[len(day) - 4 :] if len(day) < 10 else day


def console(slug="nes", released=None, na=None, eu=None, jp=None):
    return SimpleNamespace(slug=slug, released=released, released_na=na, released_eu=eu, released_jp=jp)


def test_every_entry_is_a_real_console_region_and_day_with_its_sources():
    seen = set()
    for d in DAYS:
        assert d.slug in BY_SLUG and d.region in launch_days.REGIONS
        assert (d.slug, d.region) not in seen, d
        seen.add((d.slug, d.region))
        assert WIKIPEDIA.match(d.wikipedia), d
        if d.day != NEVER:
            date.fromisoformat(_whole(d.day))  # a real day, month or year
            assert d.second and d.second.startswith(("https://", "http://")), d
            assert "wikipedia.org" not in d.second, d
    for f in FIXES:
        assert f.slug in BY_SLUG and f.region in launch_days.REGIONS and f.wrong != f.day
        assert WIKIPEDIA.match(f.wikipedia), f
        assert f.day is None or re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", f.day), f


def test_the_main_consoles_have_their_days():
    days = {(d.slug, d.region): d.day for d in DAYS}
    for slug in ("ps1", "ps2", "ps3", "ps4", "wii", "wiiu", "switch", "dreamcast", "xbox360", "xboxone"):
        assert all(len(days[(slug, r)]) == 10 for r in launch_days.REGIONS), slug
    assert days[("n64", "jp")] == "1996-06-23" and days[("gbc", "na")] == "1998-11-18"
    assert days[("ws", "na")] == NEVER and days[("vboy", "eu")] == NEVER


def test_no_region_starts_long_before_or_after_the_first_launch():
    """A regional day before the console's first day anywhere can't be right;
    more than 4 years after it usually means the wrong console (the NES
    reached Europe 3 years after Japan, which is right)."""
    by_console: dict[str, list[str]] = {}
    for d in DAYS:
        if d.day != NEVER:
            by_console.setdefault(d.slug, []).append(d.day)
    for slug, days in by_console.items():
        whole = sorted(_whole(d) for d in days)
        first, last = date.fromisoformat(whole[0]), date.fromisoformat(whole[-1])
        assert (last - first).days < 4 * 365, slug


def test_a_gap_is_filled_and_a_month_made_exact():
    nes = console("nes", released="1983-07-15", na="1985-10-18", eu="1986-09", jp=None)
    assert launch_days.apply(nes) is True
    assert (nes.released_na, nes.released_eu, nes.released_jp) == ("1985-10-18", "1986-09-01", "1983-07-15")
    assert launch_days.apply(nes) is False  # safe to run again


def test_wikidatas_own_day_and_a_disagreeing_month_are_kept(monkeypatch):
    monkeypatch.setattr(
        launch_days,
        "_table",
        lambda: ((Day("x", "na", "1990-05-05", "w"), Day("x", "eu", "1991-02-02", "w")), ()),
    )
    row = console("x", released="1990-05-01", na="1990-05-01", eu="1992-03")
    assert launch_days.apply(row) is False
    assert (row.released_na, row.released_eu) == ("1990-05-01", "1992-03")


def test_a_correction_needs_the_exact_wrong_value():
    md = console("md", released="1988-10-29", na="1998-08-14", eu="1990-11-30", jp="1988-10-29")
    assert launch_days.apply(md) is True
    assert (md.released_na, md.released_eu, md.released_jp) == ("1989-08", "1990-09", "1988-10-29")
    # Fixed on Wikidata later: its own value wins.
    md = console("md", released="1988-10-29", na="1989-08-14", jp="1988-10-29")
    launch_days.apply(md)
    assert md.released_na == "1989-08-14"


def test_a_wrong_first_day_is_worked_out_again():
    ngp = console("ngp", released="1999-03-16", na="1999-08-06", eu="1999-10-01", jp="1999-03-16")
    assert launch_days.apply(ngp) is True
    assert (ngp.released, ngp.released_na, ngp.released_eu, ngp.released_jp) == (
        "1998-10-28",
        None,
        None,
        "1998-10-28",
    )
    assert launch_days.first_full_day(ngp) == "1998-10-28"


def test_a_console_with_nothing_from_wikidata_gets_its_first_day():
    three = console("3do")
    launch_days.apply(three)
    assert (three.released, three.released_na, three.released_jp) == (
        "1993-10-04",
        "1993-10-04",
        "1994-03-20",
    )
    assert three.released_eu is None  # Wikipedia's day had no second source


def test_a_first_month_counts_when_it_came_first():
    # The Neo Geo Pocket Color: Japan known only to the month, and first.
    ngpc = console("ngpc")
    assert launch_days.apply(ngpc) is True
    assert (ngpc.released, ngpc.released_jp, ngpc.released_na) == ("1999-03", "1999-03", "1999-08-06")
    assert launch_days.apply(ngpc) is False  # safe to run again
    # The IGDB rule takes the month's first day, not the later full day.
    assert launch_days.first_day(ngpc) == "1999-03-01"
    assert launch_days.first_full_day(ngpc) == "1999-08-06"
    # A more exact day from Wikidata stays.
    ngpc = console("ngpc", released="1999-03-19", jp="1999-03-19")
    launch_days.apply(ngpc)
    assert ngpc.released == ngpc.released_jp == "1999-03-19"


def test_the_astrocade_and_the_neo_geo_get_their_days():
    astro, neo = console("astrocade"), console("neogeo")
    launch_days.apply(astro)
    launch_days.apply(neo)
    assert (astro.released, astro.released_na) == ("1978-01", "1978-01")
    assert (neo.released, neo.released_jp, neo.released_eu, neo.released_na) == (
        "1990-04-26",
        "1990-04-26",
        "1991",
        None,
    )
    assert launch_days.first_day(astro) == "1978-01-01"
    assert launch_days.first_day(console("x", released="1990")) is None
    assert launch_days.first_day(console("x")) is None


def test_never_sold_regions():
    assert launch_days.never_sold("ws") == ["na", "eu"]
    assert launch_days.never_sold("nes") == []
    assert launch_days.first_full_day(console("x", released="1990", na="1991-04")) is None


def test_the_console_page_says_where_it_was_never_sold(admin_client, wiki):
    assert admin_client.post("/api/data/reference/refresh").json()["run"]["ok"] is True
    ws = admin_client.get("/api/consoles/ws").json()
    assert [r["date"] for r in ws["releases"]] == ["1999-03-04"]
    assert [r["region"] for r in ws["not_sold"]] == ["na", "eu"]
    assert ws["launch_day"] is True
    nes = admin_client.get("/api/consoles/nes").json()
    assert {r["region"]: r["date"] for r in nes["releases"]}["eu"] == "1986-09-01"
    assert nes["not_sold"] == []
    # Only a year or a month known: no Launch games list.
    odyssey = admin_client.get("/api/consoles/odyssey").json()
    assert odyssey["launch_day"] is False


@pytest.mark.parametrize("slug", sorted({d.slug for d in DAYS}))
def test_every_console_in_the_table_takes_its_days_cleanly(slug):
    row = console(slug)
    launch_days.apply(row)
    for r in launch_days.REGIONS:
        v = getattr(row, f"released_{r}")
        assert v is None or row.released <= v
