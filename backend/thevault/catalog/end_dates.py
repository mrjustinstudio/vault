"""Console end dates kept by hand, for consoles Wikidata gives none, or a
wrong one, and consoles still on sale that the timeline would otherwise
take for ended.

Wikidata has no "discontinued date" (P2669) for most of these consoles, nor
any other end date: no service retirement, end time or end-time qualifier
(checked 2026-12-30). Without one, the timeline can only guess where a
console's bar stops. An entry fills the date only while the console has
none, so a date that reaches Wikidata later wins. It replaces a stored date
only when that date is one it lists in `replaces`: an earlier value of the
entry itself (so a corrected entry reaches servers that have the old one),
or a wrong date Wikidata gives or once gave. Nothing here is ever written
back to Wikidata or Wikipedia.

Every date below is the last one the console's English Wikipedia article
gives on its "Discontinued" line, on the revision linked beside it: the
day it stopped being made everywhere, or the month or year where that is
all the article gives. `cited` names the source the article cites for
that date, where it cites one. ON_SALE marks a console the article says is
still made: its timeline bar runs to today until a real end date is known.
A console is left out when its article doesn't give the date plainly: the
Pokémon Mini's is marked "citation needed", and the TurboGrafx-CD has no
article of its own (its dates there are the base console's).

When an entry's day changes, put the old day in its `replaces`: tests/
test_end_dates.py holds every day that has gone out, and fails otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass

ON_SALE = "on sale"


@dataclass(frozen=True)
class End:
    slug: str
    # YYYY-MM-DD, or YYYY-MM or YYYY where that is all the article gives;
    # ON_SALE; or None: no end date is known, so the dates in `replaces` go.
    day: str | None
    # The article's revision the date was read from (a permanent link).
    wikipedia: str
    cited: str | None = None
    # Stored dates this entry puts right (see the top of this file).
    replaces: tuple[str, ...] = ()


def _wp(title: str, oldid: int) -> str:
    return f"https://en.wikipedia.org/w/index.php?title={title}&oldid={oldid}"


# fmt: off
ENDS: tuple[End, ...] = (
    End("odyssey", "1975", _wp("Magnavox_Odyssey", 1389037844)),
    End("a2600", "1992", _wp("Atari_2600", 1393767461),
        "Montfort and Bogost, Racing the Beam (MIT Press, 2009), p. 137"),
    End("intellivision", "1990", _wp("Intellivision", 1393718697),
        "Forster, The Encyclopedia of Consoles, Handhelds & Home Computers 1972-2005 (Gameplan, 2005), p. 42"),
    # The Famicom in Japan; the NES itself ended in 1995.
    End("nes", "2003-09-25", _wp("Nintendo_Entertainment_System", 1392609717),
        "Nintendo Online Magazine, January 2004 (nintendo.co.jp)"),
    # The machine itself; disk rewriting went on until 2003.
    End("famicom_fds", "1993", _wp("Famicom_Disk_System", 1389830249)),
    # The SG-1000 II, the last model.
    End("sg1000", "1985-10", _wp("SG-1000", 1388570026)),
    # Europe; Tectoy still makes Master System models in Brazil.
    End("sms", "1996", _wp("Master_System", 1389763585)),
    # Japan.
    End("pcengine", "1994-12-16", _wp("TurboGrafx-16", 1384843861)),
    # Majesco's Genesis in North America; Sega's own ended in 1997.
    End("md", "1999", _wp("Sega_Genesis", 1393230065)),
    # The Super Famicom in Japan.
    End("snes", "2003-09-25", _wp("Super_Nintendo_Entertainment_System", 1394091221)),
    End("gbc", "2003-03-31", _wp("Game_Boy_Color", 1393804353)),
    End("wsc", "2003", _wp("WonderSwan_Color", 1391520273)),
    End("xbox360", "2016-04-20", _wp("Xbox_360", 1391525690),
        "Spencer, \"Achievement Unlocked: 10 Years\", Xbox Wire, April 20, 2016"),
    # The 500 GB Slim in Japan, the last model; the others ended on January 5, 2021.
    End("ps4", "2024-03-28", _wp("PlayStation_4", 1393743760),
        "PlayStation Japan's PS4 page, archived March 28, 2024"),
    # Worldwide; Wikidata says 2018 (checked 2026-12-30).
    End("wiiu", "2017-01-31", _wp("Wii_U", 1389833078), replaces=("2018",)),
    # Made in every market but Europe, where all models end by mid-February
    # 2027 (checked 2026-12-30).
    End("switch", ON_SALE, _wp("Nintendo_Switch", 1392545153)),
)
# fmt: on

BY_SLUG = {e.slug: e for e in ENDS}


def still_on_sale(slug: str) -> bool:
    end = BY_SLUG.get(slug)
    return end is not None and end.day == ON_SALE


def apply(console) -> bool:
    """Puts the table's end date on a console row (models.Console) that has
    none, or one the entry replaces. Says whether anything changed. Safe to
    run again."""
    end = BY_SLUG.get(console.slug)
    if end is None:
        return False
    day = None if end.day == ON_SALE else end.day
    if console.discontinued and console.discontinued not in end.replaces:
        return False  # a date of its own (Wikidata's, or one known before)
    if console.discontinued == day:
        return False
    console.discontinued = day
    return True
