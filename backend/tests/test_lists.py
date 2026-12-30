"""Ready-made lists (services/lists.py, api/lists.py): the best of a console
with a ratings minimum, launch games by exact day per region, Japan only,
four players, one copy of each game, and What we have."""

import pytest

from thevault import models
from thevault.db import SessionLocal

from .conftest import make_user, sign_in


def catalog() -> None:
    with SessionLocal() as db:
        snes = models.Console(
            slug="snes",
            name="Super Nintendo",
            short_name="SNES",
            kind="home",
            generation=4,
            maker_name="Nintendo",
            released="1990-11-21",
            released_jp="1990-11-21",
            released_na="1991-08",  # to the month only: no launch list there
            released_eu="1992-04-11",
        )
        nes = models.Console(
            slug="nes", name="NES", short_name="NES", kind="home", generation=3, maker_name="Nintendo"
        )
        db.add_all([snes, nes])
        db.flush()
        n = 0

        def game(slug, *, console=snes, regions="USA", igdb=None, licensed=True, **facts):
            nonlocal n
            n += 1
            g = models.Game(
                console_id=console.id,
                list_key=slug,
                slug=slug,
                title=slug.replace("-", " ").title(),
                sort_title=slug,
                regions=regions,
                in_na="USA" in regions,
                in_eu="Europe" in regions,
                in_jp="Japan" in regions,
                unlicensed=not licensed,
                source="nointro",
            )
            db.add(g)
            db.flush()
            if facts or igdb:
                igdb_id = igdb or 1000 + n
                if db.get(models.IgdbGame, igdb_id) is None:
                    db.add(models.IgdbGame(id=igdb_id, name=slug))
                    db.flush()
                db.add(models.IgdbMatch(game_id=g.id, console_id=console.id, igdb_id=igdb_id, how="name"))
                db.add(models.GameFacts(game_id=g.id, console_id=console.id, igdb_id=igdb_id, **facts))
            return g

        # Best: a famous game, a good one few have rated, a middling one.
        game("chrono", user_score=95, user_count=200, critic_score=92, critic_count=20)
        game("hidden-gem", user_score=99, user_count=3)
        game("so-so", user_score=60, user_count=80)
        game("bootleg", licensed=False, user_score=99, user_count=500)
        game("nes-hit", console=nes, user_score=90, user_count=100)
        # A few players' 99 and no critics, against a game critics rated too.
        game("few-fans", user_score=99, user_count=12)
        game("critics-too", user_score=90, user_count=30, critic_score=91, critic_count=2)
        # One critic is no way round it: one critic's 60 and a few players' 99.
        game("one-critic", user_score=99, user_count=13, critic_score=60, critic_count=1)
        # One game sold as two versions: the American one is shown.
        game("quest-jp", regions="Japan", igdb=500, user_score=88, user_count=60)
        game("quest-us", regions="USA", igdb=500, user_score=88, user_count=60)
        # ...and on another console too.
        game("quest-nes", console=nes, regions="USA", igdb=500, user_score=88, user_count=60)
        # Launch day: in Japan to the day, in Europe to the day, and one
        # a day late; North America is only known to the month.
        game("launch-mario", regions="Japan", released_jp="1990-11-21", user_score=90, user_count=50)
        game("launch-eu", regions="Europe", released_eu="1992-04-11", user_score=70, user_count=20)
        game("day-late", regions="Japan", released_jp="1990-11-22", user_score=80, user_count=20)
        game("na-month", regions="USA", released_na="1991-08", user_score=80, user_count=20)
        # Japan only, with and without IGDB facts.
        game("jp-only", regions="Japan", user_score=86, user_count=30)
        game("jp-unmatched", regions="Japan")
        # Four players.
        game("party", max_players=4, user_score=75, user_count=30)
        game("duo", max_players=2, user_score=85, user_count=30)
        db.commit()


def slugs(r) -> list[str]:
    return [g["slug"] for g in r["games"]]


def get(c, kind, **params):
    r = c.get(f"/api/lists/{kind}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_best_of_a_console_with_a_ratings_minimum(admin_client):
    catalog()
    best = slugs(get(admin_client, "best", console="snes"))
    assert best[0] == "chrono"
    assert "hidden-gem" not in best  # 3 ratings, under the minimum of 10
    assert "bootleg" not in best and "nes-hit" not in best
    assert best.index("chrono") < best.index("so-so")
    every = slugs(get(admin_client, "best", console="snes", min_ratings=0))
    assert "hidden-gem" in every and "jp-unmatched" not in every
    assert slugs(get(admin_client, "best", console="snes", min_ratings=100)) == ["chrono"]
    assert "nes-hit" in slugs(get(admin_client, "best"))


def test_one_copy_of_each_game(admin_client):
    catalog()
    best = slugs(get(admin_client, "best", console="snes"))
    assert "quest-us" in best and "quest-jp" not in best


def test_a_score_from_few_ratings_counts_for_less_in_the_order(admin_client):
    catalog()
    r = get(admin_client, "best", console="snes")
    best = slugs(r)
    assert best.index("critics-too") < best.index("few-fans")
    # One critic doesn't get a few players' 99 round it.
    assert best.index("critics-too") < best.index("one-critic")
    assert {g["slug"]: g["score"] for g in r["games"]}["one-critic"] == 89
    # The score shown is the same blend as everywhere else.
    assert {g["slug"]: g["score"] for g in r["games"]}["few-fans"] == 90


def test_all_consoles_shows_a_game_once_with_its_consoles(admin_client):
    catalog()
    r = get(admin_client, "best")
    best = slugs(r)
    assert best.count("quest-us") == 1 and "quest-nes" not in best and "quest-jp" not in best
    assert r["total"] == len(best)
    quest = next(g for g in r["games"] if g["slug"] == "quest-us")
    assert [(c["slug"], c["game"]) for c in quest["consoles"]] == [("snes", "quest-us"), ("nes", "quest-nes")]
    alone = next(g for g in r["games"] if g["slug"] == "chrono")
    assert [c["slug"] for c in alone["consoles"]] == ["snes"]
    # One console picked: its own copy, and no list of consoles.
    nes = get(admin_client, "best", console="nes")
    assert "quest-nes" in slugs(nes) and "consoles" not in nes["games"][0]
    # Launch games stay one per console.
    assert "consoles" not in (get(admin_client, "launch")["games"] or [{}])[0]


def test_a_port_joins_also_on_and_a_remake_stays_apart(admin_client):
    catalog()
    with SessionLocal() as db:
        snes = db.query(models.Console).filter_by(slug="snes").one()
        nes = db.query(models.Console).filter_by(slug="nes").one()
        for n, (slug, console, igdb_id) in enumerate(
            [("trigger", snes, 700), ("trigger-port", nes, 701), ("trigger-remake", nes, 702)]
        ):
            g = models.Game(
                console_id=console.id,
                list_key=slug,
                slug=slug,
                title=slug.title(),
                sort_title=slug,
                regions="USA",
                in_na=True,
                source="nointro",
            )
            db.add(g)
            db.add(models.IgdbGame(id=igdb_id, name=slug))
            db.flush()
            db.add(models.IgdbMatch(game_id=g.id, console_id=console.id, igdb_id=igdb_id, how="name"))
            db.add(
                models.GameFacts(
                    game_id=g.id, console_id=console.id, igdb_id=igdb_id, user_score=94 - n, user_count=400
                )
            )
        # IGDB gives a port its own id; the original lists it.
        db.add(models.IgdbRelated(igdb_id=700, kind="port", other_id=701))
        db.add(models.IgdbRelated(igdb_id=700, kind="remake", other_id=702))
        db.commit()
    r = get(admin_client, "best")
    best = slugs(r)
    assert "trigger" in best and "trigger-port" not in best
    assert r["total"] == len(best)
    trigger = next(g for g in r["games"] if g["slug"] == "trigger")
    assert [(c["slug"], c["game"]) for c in trigger["consoles"]] == [
        ("snes", "trigger"),
        ("nes", "trigger-port"),
    ]
    # A remake is a game of its own.
    remake = next(g for g in r["games"] if g["slug"] == "trigger-remake")
    assert [c["slug"] for c in remake["consoles"]] == ["nes"]
    # On its own console the port is still listed.
    assert "trigger-port" in slugs(get(admin_client, "best", console="nes"))
    # Asked again (the last request saved nothing, so its table went): the same.
    again = get(admin_client, "best")
    assert slugs(again) == best
    # A link IGDB adds later counts at once: the remake made a port.
    with SessionLocal() as db:
        db.query(models.IgdbRelated).filter_by(igdb_id=700, kind="remake").delete()
        db.add(models.IgdbRelated(igdb_id=700, kind="port", other_id=702))
        db.commit()
    later = get(admin_client, "best")
    assert "trigger-remake" not in slugs(later)
    trigger = next(g for g in later["games"] if g["slug"] == "trigger")
    # Each console once: the NES has two copies now, and shows its first.
    assert [(c["slug"], c["game"]) for c in trigger["consoles"]] == [
        ("snes", "trigger"),
        ("nes", "trigger-port"),
    ]


def test_a_copy_igdb_ties_with_parent_joins_when_its_name_is_the_same(admin_client):
    """IGDB ties many ports to their game with "parent". These are IGDB's own
    ids and links (checked on a copy of a real library, Dec 30), except the
    remake, whose ids are made up."""
    catalog()
    with SessionLocal() as db:
        made: dict[str, models.Console] = {}
        for slug, name, released, kind in [
            ("psx", "PlayStation", "1994-12-03", "home"),
            ("ps2", "PlayStation 2", "2000-03-04", "home"),
            ("gc", "GameCube", "2001-09-14", "home"),
            ("nds", "Nintendo DS", "2004-11-21", "handheld"),
            ("3ds", "Nintendo 3DS", "2011-02-26", "handheld"),
        ]:
            made[slug] = models.Console(
                slug=slug,
                name=name,
                short_name=name,
                kind=kind,
                generation=5,
                maker_name="x",
                released=released,
            )
        db.add_all(made.values())
        snes = db.query(models.Console).filter_by(slug="snes").one()
        made["snes"] = snes
        db.flush()
        rows = [
            # slug, console, IGDB id, IGDB's name, score, first year
            ("ct-snes", "snes", 1802, "Chrono Trigger", 96, 1995),
            ("ct-psx", "psx", 263446, "Chrono Trigger", 95, 1999),
            ("ct-ds", "nds", 20398, "Chrono Trigger", 94, 2008),
            ("re4-gc", "gc", 974, "Resident Evil 4", 93, 2005),
            ("re4-ps2", "ps2", 145191, "Resident Evil 4", 92, 2005),
            ("dq8-ps2", "ps2", 1819, "Dragon Quest VIII: Journey of the Cursed King", 91, 2004),
            ("dq8-3ds", "3ds", 145528, "Dragon Quest VIII: Journey of the Cursed King", 90, 2015),
            ("mgs3", "ps2", 379, "Metal Gear Solid 3: Snake Eater", 89, 2004),
            ("mgs3-subsistence", "ps2", 479, "Metal Gear Solid 3: Subsistence", 88, 2005),
            ("mansion-gc", "gc", 9001, "Luigi's Mansion", 87, 2001),
            ("mansion-3ds", "3ds", 9002, "Luigi's Mansion", 86, 2018),
        ]
        for slug, console, igdb_id, name, score, year in rows:
            c = made[console]
            g = models.Game(
                console_id=c.id,
                list_key=slug,
                slug=slug,
                title=name,
                sort_title=slug,
                regions="USA",
                in_na=True,
                source="nointro",
            )
            db.add(g)
            db.add(models.IgdbGame(id=igdb_id, name=name))
            db.flush()
            db.add(models.IgdbMatch(game_id=g.id, console_id=c.id, igdb_id=igdb_id, how="name"))
            db.add(
                models.GameFacts(
                    game_id=g.id,
                    console_id=c.id,
                    igdb_id=igdb_id,
                    user_score=score,
                    user_count=400,
                    year=year,
                )
            )
        for copy, original in [(263446, 1802), (20398, 263446), (145191, 974), (145528, 1819), (479, 379)]:
            db.add(models.IgdbRelated(igdb_id=copy, kind="parent", other_id=original))
        # A remake IGDB also ties with parent stays a game of its own.
        db.add(models.IgdbRelated(igdb_id=9002, kind="parent", other_id=9001))
        db.add(models.IgdbRelated(igdb_id=9001, kind="remake", other_id=9002))
        db.commit()

    r = get(admin_client, "best", min_ratings=0)
    best = slugs(r)
    consoles = {g["slug"]: [c["slug"] for c in g["consoles"]] for g in r["games"]}
    # Followed up the chain: the DS copy's parent is the PlayStation one.
    assert "ct-snes" in best and "ct-psx" not in best and "ct-ds" not in best
    assert consoles["ct-snes"] == ["snes", "psx", "nds"]
    # Shown on the console that came out first, as every game is.
    assert "re4-ps2" in best and "re4-gc" not in best
    assert consoles["re4-ps2"] == ["ps2", "gc"]
    assert "dq8-ps2" in best and "dq8-3ds" not in best
    assert consoles["dq8-ps2"] == ["ps2", "3ds"]
    # Another name, or a remake: their own games.
    assert {"mgs3", "mgs3-subsistence", "mansion-gc", "mansion-3ds"} <= set(best)
    assert consoles["mgs3-subsistence"] == ["ps2"]
    assert consoles["mansion-3ds"] == ["3ds"]
    # On their own consoles the copies are still listed.
    assert "ct-psx" in slugs(get(admin_client, "best", console="psx", min_ratings=0))


def _copies_of(db, consoles: dict[str, str], rows: list[tuple[int, str, str, int | None]]) -> None:
    """IGDB games with one copy each: (IGDB id, name, console slug, first year)."""
    made = {}
    for slug, kind in consoles.items():
        made[slug] = models.Console(
            slug=slug, name=slug, short_name=slug, kind=kind, generation=6, maker_name="x"
        )
    db.add_all(made.values())
    db.flush()
    for igdb_id, name, console, year in rows:
        c = made[console]
        g = models.Game(
            console_id=c.id,
            list_key=f"{igdb_id}",
            slug=f"g-{igdb_id}",
            title=name,
            sort_title=name,
            regions="USA",
            in_na=True,
            source="nointro",
        )
        db.add(g)
        db.add(models.IgdbGame(id=igdb_id, name=name))
        db.flush()
        db.add(models.IgdbMatch(game_id=g.id, console_id=c.id, igdb_id=igdb_id, how="name"))
        db.add(models.GameFacts(game_id=g.id, console_id=c.id, igdb_id=igdb_id, year=year))


def test_a_handheld_copy_from_the_same_years_stays_its_own_game():
    """A parent link between a copy only on handhelds and one only on home
    consoles joins them only when their first years are HANDHELD_GAP or more
    apart (made-up ids)."""
    from thevault.services import lists

    with SessionLocal() as db:
        _copies_of(
            db,
            {
                "gba": "handheld",
                "ps2": "home",
                "gg": "handheld",
                "sms": "home",
                "switch": "hybrid",
                "ps4": "home",
                "megacd": "add-on",
                "gb": "handheld",
            },
            [
                (1, "SSX Tricky", "ps2", 2001),
                (2, "SSX Tricky", "gba", 2002),  # another game, the same years
                (3, "Sonic the Hedgehog", "sms", 1991),
                (4, "Sonic the Hedgehog", "gg", 1991),  # the same hardware: joins
                (5, "Hollow Knight", "ps4", 2018),
                (6, "Hollow Knight", "switch", 2018),  # a hybrid: no rule
                (7, "Spider-Man 2", "ps2", 2004),
                (8, "Spider-Man 2", "gba", None),  # no year: kept apart
                (9, "Sonic CD", "megacd", 1993),
                (10, "Sonic CD", "gb", 1993),  # an add-on is a home console here
                (11, "Final Fight", "megacd", 1993),
                (12, "Final Fight", "gba", 2001),  # 8 years on: a port
            ],
        )
        for copy, original in [(2, 1), (4, 3), (6, 5), (8, 7), (10, 9), (12, 11)]:
            db.add(models.IgdbRelated(igdb_id=copy, kind="parent", other_id=original))
        db.commit()
        found = lists.families(db)
    assert found.root == {4: 3, 6: 5, 12: 11}
    assert {(a, b) for a, b, _ in found.joined} == {(4, 3), (6, 5), (12, 11)}
    assert {(a, b, why) for a, b, _, why in found.kept_apart} == {
        (2, 1, "handheld"),
        (8, 7, "handheld"),
        (10, 9, "handheld"),
    }


def test_no_chain_brings_kept_apart_games_together():
    """A third game can't join two games kept apart: neither a handheld copy
    from the same years nor a remake, whichever way the links run. A parent
    with no copy here is judged by its ports' copies."""
    from thevault.services import lists

    with SessionLocal() as db:
        _copies_of(
            db,
            {"gba": "handheld", "ps2": "home", "psx": "home", "gc": "home", "ps3": "home", "xbox": "home"},
            [
                (21, "Spider-Man 2", "ps2", 2004),
                (22, "Spider-Man 2", "gba", 2004),
                (31, "Resident Evil", "psx", 1996),
                (32, "Resident Evil", "gc", 2002),  # the remake
                (33, "Resident Evil", "ps3", 2015),  # a remaster of the remake
            ],
        )
        # A version with no copy here (the PC one), with the PS2 one as its
        # port, and the GBA one only under it.
        db.add(models.IgdbGame(id=23, name="Spider-Man 2"))
        for a, kind, b in [
            (23, "port", 21),
            (22, "parent", 23),  # the GBA one under the PC one, same name
            (32, "remake", 31),
            (32, "remaster", 33),
            (33, "parent", 31),  # the remaster under the 1996 game, same name
        ]:
            db.add(models.IgdbRelated(igdb_id=a, kind=kind, other_id=b))
        db.commit()
        found = lists.families(db)

    def family(i):
        return found.root.get(i, i)

    assert family(21) == 23  # the port still joins
    assert family(22) != family(21) and family(22) != family(23)
    assert family(33) == family(32)  # the remaster still joins
    assert family(31) != family(32) and family(31) != family(33)
    assert set(found.kept_apart) == {
        (22, 23, "parent", "handheld"),
        (33, 31, "parent", "would join games kept apart"),
    }
    assert found.joined == ((21, 23, "port"),)


def test_a_handheld_copy_is_judged_by_the_home_copies_only():
    """A home game already joined to an old handheld copy still keeps a new
    handheld copy from its own years apart, and a hybrid on the home side
    leaves the rule out (made-up ids)."""
    from thevault.services import lists

    with SessionLocal() as db:
        _copies_of(
            db,
            {
                "ps2": "home",
                "gba": "handheld",
                "psp": "handheld",
                "ps4": "home",
                "switch": "hybrid",
                "vita": "handheld",
            },
            [
                (41, "Kingdom Hearts", "ps2", 2002),
                (42, "Kingdom Hearts", "gba", 2008),  # joins: 6 years on
                (43, "Kingdom Hearts", "psp", 2003),  # one year on: kept apart
                (51, "Hollow Knight", "ps4", 2018),
                (52, "Hollow Knight", "switch", 2018),
                (53, "Hollow Knight", "vita", 2018),
            ],
        )
        for a, kind, b in [(42, "parent", 41), (43, "parent", 41), (52, "port", 51), (53, "parent", 51)]:
            db.add(models.IgdbRelated(igdb_id=a, kind=kind, other_id=b))
        db.commit()
        found = lists.families(db)
    assert found.root.get(42) == 41
    assert 43 not in found.root and (43, 41, "parent", "handheld") in found.kept_apart
    # The Switch copy on the home side: not a home console only.
    assert found.root.get(53, 53) == found.root.get(51, 51)


@pytest.mark.parametrize("port_from_home", [True, False])
def test_a_port_link_beside_a_parent_link_is_asked_the_same(port_from_home):
    """IGDB often writes both for one pair: the GBA game's parent is the PS2
    one, and the PS2 one lists the GBA game as its port (or the other way
    round). Either way the pair is asked once, and the same-years handheld
    copy stays its own game. One far enough apart still joins, and a port
    with another name is asked too (live ids: SSX Tricky 186240 and 4176)."""
    from thevault.services import lists

    with SessionLocal() as db:
        _copies_of(
            db,
            {
                "gba": "handheld",
                "ps2": "home",
                "nds": "handheld",
                "snes": "home",
                "gb": "handheld",
                "nes": "home",
            },
            [
                (4176, "SSX Tricky", "ps2", 2001),
                (186240, "SSX Tricky", "gba", 2002),
                (61, "Chrono Trigger", "snes", 1995),
                (62, "Chrono Trigger", "nds", 2008),
                (71, "Mega Man", "nes", 1987),
                (72, "Mega Man: Dr. Wily's Revenge", "gb", 1991),  # 4 years on, another name
                (81, "Spider-Man 2", "ps2", 2004),
                (82, "Spider-Man 2: The Game", "gba", 2004),  # another name, same year
            ],
        )
        links = [(186240, "parent", 4176), (62, "parent", 61)]
        ports = [(4176, 186240), (61, 62), (71, 72), (81, 82)]
        for home, hand in ports:
            # "home lists hand as its port", or hand lists home the other way.
            links.append((home, "port", hand) if port_from_home else (hand, "port", home))
        for a, kind, b in links:
            db.add(models.IgdbRelated(igdb_id=a, kind=kind, other_id=b))
        db.commit()
        found = lists.families(db)

    def family(i):
        return found.root.get(i, i)

    assert family(186240) != family(4176)
    assert family(62) == family(61)
    assert family(72) == family(71)
    assert family(82) != family(81)
    kept = {frozenset((a, b)): (how, why) for a, b, how, why in found.kept_apart}
    assert kept[frozenset((186240, 4176))] == ("parent, port", "handheld")
    assert kept[frozenset((81, 82))] == ("port", "handheld")
    assert len(found.joined) == 2 and len(found.kept_apart) == 2


def test_ports_are_asked_after_home_ports_and_never_join_two_home_games():
    """Home ports are taken first, so the GBA copy is judged against every
    home copy; a handheld copy joined to one home game doesn't bring another
    home game in; and a port IGDB also calls a remake stays apart."""
    from thevault.services import lists

    with SessionLocal() as db:
        _copies_of(
            db,
            {"gba": "handheld", "ps2": "home", "xbox": "home", "snes": "home", "md": "home", "gc": "home"},
            [
                (1001, "Burnout", "gba", 2003),  # 2 years after the PS2 one
                (1003, "Burnout", "ps2", 2001),
                (1004, "Burnout", "xbox", 2003),
                (101, "Aladdin", "snes", 1993),
                (102, "Aladdin", "md", 1993),  # another game, same name
                (103, "Aladdin", "gba", 2002),  # the SNES one, 9 years on
                (111, "Metroid Prime", "gc", 2002),
                (112, "Metroid Prime", "ps2", 2002),  # made up: a "port" that's a remake
            ],
        )
        # The PC one, not here: the home copies are its ports, and the GBA
        # one is under it. By ids the GBA link would come first; the steps
        # put it after the home ones.
        db.add(models.IgdbGame(id=1002, name="Burnout"))
        for a, kind, b in [
            (1001, "parent", 1002),
            (1002, "port", 1003),
            (1002, "port", 1004),
            (103, "parent", 101),
            (103, "parent", 102),
            (111, "port", 112),
            (112, "remake", 111),
        ]:
            db.add(models.IgdbRelated(igdb_id=a, kind=kind, other_id=b))
        db.commit()
        found = lists.families(db)

    def family(i):
        return found.root.get(i, i)

    assert family(1003) == family(1004) == family(1002)
    assert family(1001) != family(1002)
    assert family(103) == family(101)
    assert family(102) != family(101)
    assert family(112) != family(111)
    kept = {frozenset((a, b)): why for a, b, _, why in found.kept_apart}
    assert kept == {
        frozenset((1001, 1002)): "handheld",
        frozenset((103, 102)): "would join two home games",
        frozenset((111, 112)): "also a remake, DLC or bundle",
    }


def test_launch_games_by_exact_day(admin_client):
    catalog()
    r = get(admin_client, "launch", console="snes")
    assert slugs(r) == ["launch-eu", "launch-mario"]
    days = {g["slug"]: g["launch"] for g in r["games"]}
    assert days["launch-mario"] == [{"region": "jp", "day": "1990-11-21"}]
    assert days["launch-eu"] == [{"region": "eu", "day": "1992-04-11"}]
    assert r["console"]["launch"] == {"na": "1991-08", "eu": "1992-04-11", "jp": "1990-11-21"}
    assert slugs(get(admin_client, "launch", console="snes", region="jp")) == ["launch-mario"]
    assert slugs(get(admin_client, "launch", console="snes", region="na")) == []


def test_japan_only_and_four_players(admin_client):
    catalog()
    japan = slugs(get(admin_client, "japan", console="snes"))
    assert {"jp-only", "jp-unmatched", "launch-mario"} <= set(japan)
    # Its American version is here, so the Japanese title isn't Japan only.
    assert "quest-jp" not in japan and "chrono" not in japan
    assert japan.index("jp-only") < japan.index("jp-unmatched")  # no score last
    assert slugs(get(admin_client, "four", console="snes")) == ["party"]


def test_what_we_have_and_the_choices(admin_client, app):
    catalog()
    with SessionLocal() as db:
        chrono = db.query(models.Game).filter_by(slug="chrono").one()
        db.add(models.ServerGame(game_id=chrono.id, console_id=chrono.console_id, status=models.SERVER_OWNED))
        db.commit()
    make_user(admin_client, "member", "member password 12345", must_change_password=False)
    client = sign_in(app, "member", "member password 12345")
    assert slugs(get(client, "best", console="snes", have="ours")) == ["chrono"]
    choices = client.get("/api/lists").json()
    assert [c["slug"] for c in choices["consoles"]] == ["snes", "nes"]
    assert 10 in choices["min_ratings"]
    assert client.get("/api/lists/best", params={"console": "nope"}).status_code == 404
    assert client.get("/api/lists/worst").status_code == 422


def test_a_game_had_only_in_its_japanese_version_still_shows(admin_client):
    catalog()
    with SessionLocal() as db:
        jp = db.query(models.Game).filter_by(slug="quest-jp").one()
        db.add(models.ServerGame(game_id=jp.id, console_id=jp.console_id, status=models.SERVER_OWNED))
        db.commit()
    assert slugs(get(admin_client, "best", console="snes", have="ours")) == ["quest-jp"]
    assert "quest-us" in slugs(get(admin_client, "best", console="snes"))
