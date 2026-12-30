"""Game pages link developers and publishers to company pages, series to
series pages, and the same game on other consoles."""

import json

from thevault import models
from thevault.db import SessionLocal
from thevault.text import name_key


def console(db, slug, name, released):
    c = models.Console(
        slug=slug,
        name=name,
        short_name=slug.upper(),
        kind="home",
        generation=3,
        maker_name="Someone",
        released=released,
    )
    db.add(c)
    db.flush()
    return c


def game(db, c, slug, title, listed=True):
    g = models.Game(
        console_id=c.id,
        list_key=f"{c.slug}-{slug}",
        slug=slug,
        title=title,
        sort_title=title.lower(),
        regions="USA",
        in_na=True,
        listed=listed,
        source="nointro",
    )
    db.add(g)
    db.flush()
    return g


def add_catalog() -> None:
    with SessionLocal() as db:
        nes = console(db, "nes", "Nintendo Entertainment System", "1983-07-15")
        ps1 = console(db, "ps1", "PlayStation", "1994-12-03")
        gb = console(db, "gb", "Game Boy", "1989-04-21")
        mm = game(db, nes, "mega-man", "Mega Man")
        mm_ps1 = game(db, ps1, "mega-man", "Mega Man")
        game(db, nes, "tetris", "Tetris")
        game(db, gb, "tetris", "Tetris")
        game(db, ps1, "tetris", "Tetris", listed=False)
        db.add(
            models.IgdbGame(
                id=10,
                name="Mega Man",
                data=json.dumps(
                    {
                        "developers": ["Capcom Co., Ltd."],
                        "publishers": ["Capcom", "Nintendo", "SEGA Corp.", "Sega"],
                        "series": ["The Mega Man", "Rockman"],
                    }
                ),
            )
        )
        db.flush()
        db.add(models.IgdbMatch(game_id=mm.id, console_id=nes.id, igdb_id=10, how="name"))
        db.add(models.IgdbMatch(game_id=mm_ps1.id, console_id=ps1.id, igdb_id=10, how="name"))
        for i, (slug, name) in enumerate(
            [
                ("capcom", "Capcom"),
                ("nintendo", "Nintendo"),
                ("sega", "Sega"),
                ("sega-corporation", "Sega Corporation"),
            ]
        ):
            db.add(models.Company(wikidata_id=f"Q{i + 1}", slug=slug, name=name))
        db.add(models.Series(wikidata_id="Q100", slug="mega-man", name="Mega Man"))
        db.commit()


def test_makers_and_series_link_to_their_pages(admin_client):
    add_catalog()
    page = admin_client.get("/api/consoles/nes/games/mega-man").json()
    links = page["igdb"]["links"]
    # "SEGA Corp." could be either Sega page, so it gets neither; "Sega" is exact.
    assert links["companies"] == {
        "Capcom Co., Ltd.": "capcom",
        "Capcom": "capcom",
        "Nintendo": "nintendo",
        "Sega": "sega",
    }
    assert links["series"] == {"The Mega Man": "mega-man"}
    # The names themselves are as IGDB has them.
    assert page["igdb"]["developers"] == ["Capcom Co., Ltd."]


def test_the_same_game_on_other_consoles(admin_client):
    add_catalog()
    mm = admin_client.get("/api/consoles/nes/games/mega-man").json()
    assert mm["also_on"] == [
        {
            "console": {"slug": "ps1", "name": "PlayStation", "short_name": "PS1"},
            "slug": "mega-man",
            "title": "Mega Man",
            "variant": None,
        }
    ]
    # Without an IGDB match, the very same title; never a game the lists dropped.
    tetris = admin_client.get("/api/consoles/nes/games/tetris").json()
    assert [o["console"]["slug"] for o in tetris["also_on"]] == ["gb"]
    assert admin_client.get("/api/consoles/gb/games/tetris").json()["also_on"][0]["console"]["slug"] == "nes"


def test_name_keys():
    assert name_key("Capcom Co., Ltd.") == name_key("CAPCOM") == "capcom"
    assert name_key("The Legend of Zelda") == "legend of zelda"
    assert name_key("Pokémon") == "pokemon"
    assert name_key("Konami Group Corporation") == "konami"
    assert name_key("Nintendo EAD") == "nintendo ead"
    assert name_key("Ben & Jerry") == "ben and jerry"
    assert name_key("The") == "the" and name_key("Co") == "co"
