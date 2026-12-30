"""Console launch days kept by hand, for where Wikidata has none, or a wrong one.

Wikidata gives most consoles' first day in each region, but often only the
month or the year, and now and then a wrong day. This table fills a region
only where Wikidata has no day for it (or only the year or month it
agrees with), and corrects a day only while
Wikidata still gives the exact wrong value listed (so a fix made on Wikidata
later wins). Nothing here is ever written back to Wikidata or Wikipedia.

Every day below was checked against the console's English Wikipedia article
and one more source, both linked beside it. Where the two agree only on the
month or the year, the table holds that (a console's first month anywhere
still counts, so a region known only to the month isn't left out when it
came first). Where they don't agree even on the year, the region is left
out. NEVER marks a region the console was never sold in.

Regions: na is the first day in the United States or Canada, eu the first
day in any European country, jp Japan.

launch_days_data.py holds the table itself.
"""

from __future__ import annotations

from dataclasses import dataclass

REGIONS = ("na", "eu", "jp")
NEVER = "never"


@dataclass(frozen=True)
class Day:
    slug: str
    region: str
    # YYYY-MM-DD, or YYYY-MM or YYYY where that is all the sources agree
    # on, or NEVER.
    day: str
    wikipedia: str
    second: str | None = None


@dataclass(frozen=True)
class Fix:
    """Wikidata says `wrong`; the console's first day there was `day` (a
    date of any precision), or None: not known, so the wrong value goes."""

    slug: str
    region: str
    wrong: str
    day: str | None
    wikipedia: str
    second: str | None = None


def _full(value: str | None) -> bool:
    return bool(value) and len(value) == 10


def _earlier(a: str | None, b: str | None) -> str | None:
    """The earlier of two dates of any precision (compared on the precision
    they share; on a tie, the more precise one)."""
    if not a:
        return b
    if not b:
        return a
    n = min(len(a), len(b))
    if a[:n] != b[:n]:
        return a if a[:n] < b[:n] else b
    return a if len(a) >= len(b) else b


def _table():
    from .launch_days_data import DAYS, FIXES

    return DAYS, FIXES


def never_sold(slug: str) -> list[str]:
    """The regions this console was never sold in, in REGIONS order."""
    days, _ = _table()
    gone = {d.region for d in days if d.slug == slug and d.day == NEVER}
    return [r for r in REGIONS if r in gone]


def apply(console) -> bool:
    """Puts the table's days on a console row (models.Console) holding
    Wikidata's. Says whether anything changed. Safe to run again."""
    days, fixes = _table()
    changed = False
    first_was_wrong = False
    for fix in fixes:
        if fix.slug != console.slug:
            continue
        attr = f"released_{fix.region}"
        if getattr(console, attr) == fix.wrong:
            setattr(console, attr, fix.day)
            first_was_wrong = first_was_wrong or console.released == fix.wrong
            changed = True
    for d in days:
        if d.slug != console.slug:
            continue
        attr = f"released_{d.region}"
        if d.day == NEVER:
            continue
        have = getattr(console, attr)
        # Only a gap, or Wikidata's year or month made exact: a day that
        # disagrees with Wikidata needs a Fix, which names what it replaces.
        if have != d.day and (not have or (not _full(have) and d.day.startswith(have))):
            setattr(console, attr, d.day)
            changed = True
    # The first day anywhere: the earliest region, unless Wikidata knows an
    # earlier one elsewhere (Wikidata's own first day stays unless it was a
    # wrong value corrected above).
    first = None if first_was_wrong else console.released
    for r in REGIONS:
        first = _earlier(first, getattr(console, f"released_{r}"))
    if first != console.released:
        console.released = first
        changed = True
    return changed


def first_day(console) -> str | None:
    """When the console first came out anywhere, as YYYY-MM-DD: the day where
    it is known to the day, the 1st where only the month is. None when only
    the year is known, or nothing."""
    first = console.released
    for r in REGIONS:
        first = _earlier(first, getattr(console, f"released_{r}"))
    if not first or len(first) < 7:
        return None
    return first if _full(first) else f"{first[:7]}-01"


def first_full_day(console) -> str | None:
    """The console's earliest launch day known to the day, or None."""
    known = [v for v in (console.released, *(getattr(console, f"released_{r}") for r in REGIONS)) if _full(v)]
    return min(known) if known else None
