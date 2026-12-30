"""For you and Worth looking for (services/suggesting.py, api/suggest.py):
the check from the ratings plan (hide some of a made-up person's liked games
and see that they come back near the top), the reasons, what's left out,
too few ratings, and picking together."""

import random

from thevault import models
from thevault.db import SessionLocal
from thevault.services import suggesting

from .conftest import make_user, sign_in

# A made-up catalog: three series, each with its developer and genre, and
# games of no series to fill the lists.
SERIES = {
    "quest": ("Questy Soft", "Role-playing (RPG)", 8),
    "racer": ("Fast Co", "Racing", 8),
    "kick": ("Ball Inc", "Sport", 8),
}
FILLER = 40


def catalog() -> dict[str, list[str]]:
    """Make the catalog; returns each series' game slugs ("other" for the rest)."""
    rng = random.Random(3)
    out: dict[str, list[str]] = {name: [] for name in [*SERIES, "other"]}
    genres = ["Platform", "Puzzle", "Shooter", "Fighting", "Adventure"]
    devs = ["Studio A", "Studio B", "Studio C", "Studio D"]
    with SessionLocal() as db:
        nes = models.Console(
            slug="nes",
            name="Nintendo Entertainment System",
            short_name="NES",
            kind="home",
            generation=3,
            maker_name="Nintendo",
        )
        db.add(nes)
        db.flush()
        n = 0

        def game(slug, tags, score):
            nonlocal n
            n += 1
            g = models.Game(
                console_id=nes.id,
                list_key=slug,
                slug=slug,
                title=slug.replace("-", " ").title(),
                sort_title=slug,
                regions="USA",
                in_na=True,
                source="nointro",
            )
            db.add(g)
            db.add(models.IgdbGame(id=n, name=slug))
            db.flush()
            db.add(models.IgdbMatch(game_id=g.id, console_id=nes.id, igdb_id=n, how="name"))
            db.add(
                models.GameFacts(game_id=g.id, console_id=nes.id, igdb_id=n, user_score=score, user_count=40)
            )
            for kind, name in tags:
                db.add(models.GameTag(game_id=g.id, kind=kind, name=name))

        for name, (dev, genre, count) in SERIES.items():
            for i in range(count):
                slug = f"{name}-{i + 1}"
                game(slug, [("series", name), ("dev", dev), ("genre", genre), ("theme", "Action")], 70 + i)
                out[name].append(slug)
        for i in range(FILLER):
            slug = f"other-{i + 1}"
            tags = [("dev", rng.choice(devs)), ("genre", rng.choice(genres)), ("theme", "Action")]
            game(slug, tags, rng.randint(55, 95))
            out["other"].append(slug)
        db.commit()
    return out


def rate(c, slug, rating):
    r = c.put(f"/api/consoles/nes/games/{slug}/rating", json={"rating": rating})
    assert r.status_code == 200, r.text


def suggest(c, kind="worth", **params):
    r = c.get("/api/suggestions", params={"kind": kind, "limit": 50, **params})
    assert r.status_code == 200, r.text
    return r.json()


def test_hidden_liked_games_come_back_at_the_top_and_disliked_ones_stay_away(admin_client):
    games = catalog()
    # Loves the quest series, can't stand the kick series, and has played
    # some others; three quest games are held back.
    held = games["quest"][5:]
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 95)
    for slug in games["kick"][:4]:
        rate(admin_client, slug, 15)
    for slug in games["other"][:3]:
        rate(admin_client, slug, 60)
    answer = suggest(admin_client)
    assert answer["enough"] is True and answer["rated"] == 12
    slugs = [g["slug"] for g in answer["games"]]
    assert set(slugs[:3]) == set(held)
    # Nothing rated comes again, and the disliked series doesn't come at all.
    assert not set(slugs) & set(games["quest"][:5] + games["kick"] + games["other"][:3])
    # Each says why, naming the person's own rating.
    why = answer["games"][0]["reason"]
    assert (
        why["kind"] == "rated" and why["rating"] == 95 and why["why"] == "series" and why["name"] == "quest"
    )
    assert why["game"]["slug"] in games["quest"][:5] and why["game"]["console"]["short_name"] == "NES"


def test_for_you_is_games_someone_has_and_worth_looking_for_the_rest(admin_client):
    games = catalog()
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 90)
    assert admin_client.put(
        f"/api/consoles/nes/games/{games['quest'][6]}/mark", json={"mark": "own", "form": "shelf"}
    ).json()["owned"]
    with SessionLocal() as db:
        g = db.query(models.Game).filter_by(slug=games["quest"][7]).one()
        db.add(models.ServerGame(game_id=g.id, console_id=g.console_id, status=models.SERVER_OWNED))
        db.commit()
    mine = [g["slug"] for g in suggest(admin_client, "for_you")["games"]]
    # The shelf game and the server game, and nothing nobody has.
    assert set(mine[:2]) == {games["quest"][6], games["quest"][7]}
    assert not set(mine) & set(games["quest"][5:6] + games["racer"])
    worth = [g["slug"] for g in suggest(admin_client)["games"]]
    assert games["quest"][5] in worth[:1]
    assert games["quest"][6] not in worth and games["quest"][7] not in worth


def test_played_dropped_and_not_for_me_are_left_out_and_not_for_me_comes_back(admin_client):
    games = catalog()
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 90)
    q6, q7, q8 = games["quest"][5:]
    assert (
        admin_client.put(
            f"/api/consoles/nes/games/{q6}/play",
            json={"status": "playing", "started_on": None, "finished_on": None},
        ).status_code
        == 200
    )
    assert (
        admin_client.put(
            f"/api/consoles/nes/games/{q7}/play",
            json={"status": "backlog", "started_on": None, "finished_on": None},
        ).status_code
        == 200
    )
    assert (
        admin_client.put(f"/api/consoles/nes/games/{q8}/hide", json={"kind": "not_for_me"}).status_code == 204
    )
    answer = suggest(admin_client)
    slugs = [g["slug"] for g in answer["games"]]
    # Playing is left out; Backlog is still to be played, so it stays.
    assert q6 not in slugs and q8 not in slugs and slugs[0] == q7
    assert answer["set_aside"] == 1
    assert admin_client.delete("/api/suggestions/not-for-me").json() == {"brought_back": 1}
    assert q8 in [g["slug"] for g in suggest(admin_client)["games"]]


def test_dropped_votes_against_like_a_low_rating(admin_client):
    games = catalog()
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 90)
    for slug in games["racer"][:5]:
        assert (
            admin_client.put(
                f"/api/consoles/nes/games/{slug}/play",
                json={"status": "dropped", "started_on": None, "finished_on": None},
            ).status_code
            == 200
        )
    slugs = [g["slug"] for g in suggest(admin_client)["games"]]
    assert not set(slugs) & set(games["racer"])


def test_under_five_ratings_says_so_and_shows_the_best_rated(admin_client):
    games = catalog()
    for slug in games["quest"][:4]:
        rate(admin_client, slug, 90)
    answer = suggest(admin_client)
    assert answer["enough"] is False and answer["rated"] == 4 and answer["needed"] == 5
    scores = [g["reason"]["score"] for g in answer["games"]]
    assert answer["games"][0]["reason"]["kind"] == "liked"
    # Best first (series spread out may move a game down, never up past a better one of its own series).
    assert scores[0] == max(scores)
    assert not {g["slug"] for g in answer["games"]} & set(games["quest"][:4])


def test_picking_together_suits_everyone_and_never_names_their_ratings(admin_client, app):
    games = catalog()
    make_user(admin_client, "sam", "sam password 12345", must_change_password=False)
    sam = sign_in(app, "sam", "sam password 12345")
    for c in (admin_client, sam):
        assert c.put("/api/me/pick-together", json={"on": True}).status_code == 200
    # Both like quest; only Sam likes racer, and the admin can't stand it.
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 90)
        rate(sam, slug, 85)
    for slug in games["racer"][:5]:
        rate(sam, slug, 100)
    for slug in games["racer"][:3]:
        rate(admin_client, slug, 10)
    sam_id = next(
        p["id"] for p in admin_client.get("/api/play/people").json()["people"] if p["name"] == "sam"
    )

    # Sam doesn't share ratings: only the admin's taste counts.
    answer = suggest(admin_client, **{"with": sam_id})
    assert answer["with"] == [{"id": sam_id, "name": "sam", "counted": False}]
    # Sam shares: a game has to suit both, so racer stays away.
    assert sam.put("/api/me/share-ratings", json={"on": True}).status_code == 200
    answer = suggest(admin_client, **{"with": sam_id})
    assert answer["with"][0]["counted"] is True
    slugs = [g["slug"] for g in answer["games"]]
    assert set(slugs[:3]) == set(games["quest"][5:])
    assert not set(slugs) & set(games["racer"])
    # Games Sam played are left out for both.
    rate(sam, games["quest"][5], 80)
    slugs = [g["slug"] for g in suggest(admin_client, **{"with": sam_id})["games"]]
    assert games["quest"][5] not in slugs
    # Reasons only ever name the asking person's own ratings.
    for g in suggest(admin_client, **{"with": sam_id})["games"]:
        if g["reason"]["kind"] == "rated":
            assert g["reason"]["game"]["slug"] in games["quest"][:5] + games["racer"][:3]


def test_the_index_follows_the_catalog(admin_client):
    catalog()
    with SessionLocal() as db:
        first = suggesting.index(db)
        assert suggesting.index(db) is first
        db.add(models.GameTag(game_id=1, kind="genre", name="Puzzle"))
        db.commit()
        assert suggesting.index(db) is not first


def test_another_consoles_copy_of_a_played_game_is_left_out(admin_client):
    games = catalog()
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 90)
    with SessionLocal() as db:
        snes = models.Console(
            slug="snes",
            name="Super Nintendo",
            short_name="SNES",
            kind="home",
            generation=4,
            maker_name="Nintendo",
        )
        db.add(snes)
        db.flush()
        q1 = db.query(models.Game).filter_by(slug=games["quest"][0]).one()
        q2 = db.query(models.Game).filter_by(slug=games["quest"][1]).one()
        q2_igdb = db.query(models.IgdbMatch).filter_by(game_id=q2.id).one().igdb_id
        tags = [("series", "quest"), ("dev", "Questy Soft"), ("genre", "Role-playing (RPG)")]
        # The same title on another console, and a remake IGDB keeps apart.
        for slug, title, sort, igdb in (
            ("quest-1", q1.title, q1.sort_title, None),
            ("quest-2-remake", "Quest Two Again", "quest two again", 900),
        ):
            g = models.Game(
                console_id=snes.id,
                list_key=slug,
                slug=slug,
                title=title,
                sort_title=sort,
                regions="USA",
                in_na=True,
                source="nointro",
            )
            db.add(g)
            db.flush()
            for kind, name in tags:
                db.add(models.GameTag(game_id=g.id, kind=kind, name=name))
            if igdb:
                db.add(models.IgdbGame(id=igdb, name=title))
                db.flush()
                db.add(models.IgdbMatch(game_id=g.id, console_id=snes.id, igdb_id=igdb, how="name"))
                db.add(models.IgdbRelated(igdb_id=q2_igdb, kind="remake", other_id=igdb))
        db.commit()
    r = admin_client.get("/api/suggestions", params={"kind": "worth", "limit": 50}).json()
    found = {(g["console"]["slug"], g["slug"]) for g in r["games"]}
    assert ("snes", "quest-1") not in found and ("snes", "quest-2-remake") not in found
    assert ("nes", games["quest"][5]) in found


def test_others_private_marks_change_nothing_for_me(admin_client, app):
    """Picking with someone: what they own and finished counts (their switch
    says so). What they play, dropped or played counts only if they share
    their ratings, and what they said was not for them never does."""
    games = catalog()
    make_user(admin_client, "sam", "sam password 12345", must_change_password=False)
    sam = sign_in(app, "sam", "sam password 12345")
    for c in (admin_client, sam):
        assert c.put("/api/me/pick-together", json={"on": True}).status_code == 200
    for slug in games["quest"][:5]:
        rate(admin_client, slug, 90)
    sam_id = next(
        p["id"] for p in admin_client.get("/api/play/people").json()["people"] if p["name"] == "sam"
    )

    def slugs():
        return [g["slug"] for g in suggest(admin_client, **{"with": sam_id})["games"]]

    before = slugs()
    quest = games["quest"]
    assert sam.put(f"/api/consoles/nes/games/{quest[5]}/hide", json={"kind": "not_for_me"}).status_code == 204
    for slug, status in ((quest[6], "dropped"), (quest[7], "playing"), (games["other"][0], "played")):
        assert sam.put(f"/api/consoles/nes/games/{slug}/play", json={"status": status}).status_code == 200
    assert slugs() == before
    # Finished counts, as the switch says.
    assert (
        sam.put(f"/api/consoles/nes/games/{games['other'][1]}/play", json={"status": "finished"}).status_code
        == 200
    )
    assert games["other"][1] in before and games["other"][1] not in slugs()
    # Sharing ratings: playing, dropped and played count; Not for me still doesn't.
    assert sam.put("/api/me/share-ratings", json={"on": True}).status_code == 200
    now = slugs()
    assert not {quest[6], quest[7], games["other"][0]} & set(now)
    assert quest[5] in now


def test_one_copy_of_a_game_and_series_spread_out():
    """Two copies of one IGDB game show once (the one for the console the
    person has most games on); a series takes at most SERIES_PER_PAGE places
    in each page, the rest moved down, never out."""
    ix = suggesting.Index(
        features={g: (("series", "mario"),) for g in range(1, 11)},
        rarity={},
        igdb_of={1: 100, 2: 100, 3: 300, 30: 301, 31: 302},
        games_of={},
        similar={},
        forms={300: {301}, 301: {300, 302}, 302: {301}},
        # 301 is a port of 300, 302 a remaster of 301; 500 remakes both 3 and 300.
        family=suggesting._families({301: {300}, 302: {301}, 500: {300, 400}}),
        same={},
        quality={},
        known={1: 50, 2: 50},
        region={1: 1, 2: 0},
        console={1: 7, 2: 8},
    )
    # 31 is a form of a form of 3 (a chain): still one game.
    ranked = [(1, 9.0), (2, 8.9), (3, 8.0), (30, 7.9), (31, 7.8)]
    assert suggesting.one_copy(ix, ranked, {8: 4}) == [(2, 9.0), (3, 8.0)]
    assert suggesting.one_copy(ix, ranked, {}) == [(2, 9.0), (3, 8.0)]  # then North America
    # A remake of two games stays its own; a loop of forms doesn't hang.
    assert suggesting._families({500: {300, 400}}) == {500: 500}
    # A remaster listed under a game and under its port is still that game.
    assert suggesting._families({20: {10}, 30: {10, 20}}) == {20: 10, 30: 10}
    assert suggesting._families({1: {2}, 2: {1}}) == {1: 1, 2: 1}
    # A long chain, and layers of shared forms, take one visit each.
    chain = {i: {i - 1} for i in range(1, 5000)}
    assert suggesting._families(chain)[4999] == 0
    layers = {i: {i - 1 - (i % 2), i - 2 - (i % 2)} for i in range(2, 80)}
    started = __import__("time").perf_counter()
    suggesting._families(layers)
    assert __import__("time").perf_counter() - started < 1
    many = [(g, 100.0 - g) for g in range(1, 11)] + [(g, 50.0 - g) for g in range(11, 60)]
    out = suggesting.spread(ix, many)
    assert sorted(out) == sorted(many)
    # Every full page; the last one holds what's left when nothing else is.
    for at in range(0, len(out) - suggesting.PAGE + 1, suggesting.PAGE):
        page = out[at : at + suggesting.PAGE]
        assert sum(1 for g, _ in page if g <= 10) <= suggesting.SERIES_PER_PAGE
    assert out[:3] == many[:3] and out[3] == many[10]
    assert suggesting.spread(ix, many) == out


def test_before_five_ratings_a_few_players_score_counts_for_less(admin_client):
    catalog()
    with SessionLocal() as db:
        nes = db.query(models.Console).filter_by(slug="nes").one()
        for n, (slug, facts) in enumerate(
            {
                # A few players' 99 and no critics (American Chopper's shape)...
                "chopper": {"user_score": 99, "user_count": 15},
                # ...and a famous game critics rated too.
                "classic": {"user_score": 90, "user_count": 300, "critic_score": 92, "critic_count": 10},
            }.items(),
            start=900,
        ):
            g = models.Game(
                console_id=nes.id,
                list_key=slug,
                slug=slug,
                title=slug.title(),
                sort_title=slug,
                regions="USA",
                in_na=True,
                source="nointro",
            )
            db.add(g)
            db.add(models.IgdbGame(id=n, name=slug))
            db.flush()
            db.add(models.IgdbMatch(game_id=g.id, console_id=nes.id, igdb_id=n, how="name"))
            db.add(models.GameFacts(game_id=g.id, console_id=nes.id, igdb_id=n, **facts))
        db.commit()
    games = suggest(admin_client)["games"]
    order = [g["slug"] for g in games]
    assert order[0] == "classic" and order.index("classic") < order.index("chopper")
    # The score each says stays the same blend.
    assert next(g for g in games if g["slug"] == "chopper")["reason"]["score"] == 92
