"""What should we play? The filters over the game facts (services/facts.py).

Everything here reads the two filter tables and the person's own marks and
play status. What IGDB doesn't say is never taken as "no": a filter that
needs a fact leaves out the games without it, and `unknown` counts them so
the page can say how many it couldn't judge.

Players:
  one       IGDB's game modes include Single player.
  two       more than one person: the game modes, or an exact count of 2 or more.
  four      an exact same-room count of 4 or more (game modes can't say this).
  coop      with two or four: the players play together, by the modes or an
            exact co-op count big enough.

Moods are plain words over IGDB's genres and themes (MOODS). A game with no
genre and no theme can't be judged for a mood.

Have:
  ours      on the server, or marked I own this (the default: only what we have).
  server    on the server.
  mine      marked I own this.
  all       every game, had or not.

Picking together: `others` are the people picking with this person, each of
whom turned on "Others here can pick games with you" (api/play.py checks that
on every request). Their own marks count for "ours" and "mine", and a game
any of them finished is left out like one of your own.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session

from ..models import (
    MARK_OWN,
    SERVER_OWNED,
    Console,
    Game,
    GameFacts,
    GameTag,
    Mark,
    Play,
    ServerGame,
    User,
)

PLAYERS = ("any", "one", "two", "four")
HAVE = ("ours", "server", "mine", "all")

# Mood: (IGDB genres, IGDB themes). Names are IGDB's own, in English.
MOODS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "relaxed": (
        ("Puzzle", "Simulator", "Card & Board Game", "Pinball", "Quiz/Trivia"),
        ("Kids", "Educational", "Sandbox"),
    ),
    "scary": ((), ("Horror", "Survival", "Thriller")),
    "funny": ((), ("Comedy", "Party")),
    "quick": (("Fighting", "Arcade", "Pinball", "Racing", "Hack and slash/Beat 'em up", "Shooter"), ()),
    "story": (
        ("Role-playing (RPG)", "Adventure", "Visual Novel", "Point-and-click"),
        ("Drama", "Mystery", "Romance"),
    ),
    "brainy": (
        ("Strategy", "Turn-based strategy (TBS)", "Real Time Strategy (RTS)", "Tactical", "Puzzle"),
        ("4X (explore, expand, exploit, and exterminate)",),
    ),
}
# The score shown and sorted by: IGDB's critic and player scores together,
# each counted by how many rated it, pulled toward PRIOR as if WEIGHT more
# people had given it that. One critic's 100 then scores 75, and a game
# 13 players rated 99 scores 91, so a few ratings can't put an unknown game
# first. No ratings at all: no score, sorted last.
PRIOR, WEIGHT = 70, 5


@dataclass
class Ask:
    players: str = "any"
    coop: bool = False
    mood: str | None = None
    genres: list[str] = field(default_factory=list)
    consoles: list[str] = field(default_factory=list)
    have: str = "ours"
    hide_finished: bool = True
    # The ids of the people picking with this person (never this person).
    others: list[int] = field(default_factory=list)


# For putting games in order only (Lists' best, For you before five
# ratings): every score counts as if this many more people had rated it
# PRIOR, critics or not, so it takes many ratings to come first. With 40, a
# game 13 players and one critic rated 99 and 60 sits at 78 in the order, an
# American Chopper (50 players at 98) at 85, and Shadow of the Colossus
# (1,356 ratings at 89) stays at 88.
RANK_WEIGHT = 40


def rank_column():
    """score_column's blend, unrounded, with the stronger pull toward PRIOR
    (RANK_WEIGHT) for every game, counted by all its ratings. The score
    shown stays score_column's."""
    f = GameFacts
    critics, players = func.coalesce(f.critic_count, 0), func.coalesce(f.user_count, 0)
    total = (
        func.coalesce(f.critic_score * f.critic_count, 0) + func.coalesce(f.user_score * f.user_count, 0)
    ) + PRIOR * RANK_WEIGHT
    return case((critics + players > 0, total * 1.0 / (critics + players + RANK_WEIGHT)), else_=None)


def score_column():
    f = GameFacts
    critics, players = func.coalesce(f.critic_count, 0), func.coalesce(f.user_count, 0)
    total = (
        func.coalesce(f.critic_score * f.critic_count, 0) + func.coalesce(f.user_score * f.user_count, 0)
    ) + PRIOR * WEIGHT
    return case(
        (critics + players > 0, func.round(total * 1.0 / (critics + players + WEIGHT))),
        else_=None,
    )


def _tagged(kind: str, names) -> object:
    return exists().where(GameTag.game_id == Game.id, GameTag.kind == kind, GameTag.name.in_(list(names)))


def _any_tag() -> object:
    return exists().where(GameTag.game_id == Game.id, GameTag.kind.in_(("genre", "theme")))


def _mine(ids: list[int]):
    return exists().where(Mark.user_id.in_(ids), Mark.game_id == Game.id, Mark.status == MARK_OWN)


def _us(user: User, ask: Ask) -> list[int]:
    return [user.id, *ask.others]


def _on_server():
    return exists().where(ServerGame.game_id == Game.id, ServerGame.status == SERVER_OWNED)


def _have(ids: list[int], have: str) -> list:
    """What to pick from, for the people with these ids. Games someone has
    always count, unlicensed ones too; Everything (the whole catalog) leaves
    unlicensed games out, as the console lists do."""
    where = [Game.listed.is_(True)]
    if have == "ours":
        where.append(or_(_on_server(), _mine(ids)))
    elif have == "server":
        where.append(_on_server())
    elif have == "mine":
        where.append(_mine(ids))
    else:
        where.append(Game.unlicensed.is_(False))
    return where


def _players(ask: Ask):
    """(the clause, the clause for games it can't judge), or (None, None)."""
    f = GameFacts
    if ask.players == "one":
        return f.single.is_(True), f.single.is_(None)
    if ask.players == "two":
        if ask.coop:
            return f.coop.is_(True), f.coop.is_(None)
        return f.multiplayer.is_(True), f.multiplayer.is_(None)
    if ask.players == "four":
        if ask.coop:
            return f.coop_players >= 4, f.coop_players.is_(None)
        return f.max_players >= 4, f.max_players.is_(None)
    if ask.coop:
        return f.coop.is_(True), f.coop.is_(None)
    return None, None


def base(db: Session, user: User, ask: Ask) -> tuple[list, dict]:
    """The WHERE clauses for the games that match, and how many the players
    and mood choices couldn't judge among the games that pass the other
    filters. GameFacts is an outer join: a game IGDB never matched still
    comes up when no choice needs a fact."""
    us = _us(user, ask)
    where = _have(us, ask.have)
    if ask.hide_finished:
        where.append(
            ~exists().where(Play.user_id.in_(us), Play.game_id == Game.id, Play.status == "finished")
        )
    if ask.consoles:
        where.append(Console.slug.in_(ask.consoles))
    for name in ask.genres:
        where.append(_tagged("genre", [name]))

    unknown = {}
    players, players_unknown = _players(ask)
    mood_clause = mood_unknown = None
    if ask.mood in MOODS:
        genres, themes = MOODS[ask.mood]
        parts = []
        if genres:
            parts.append(_tagged("genre", genres))
        if themes:
            parts.append(_tagged("theme", themes))
        mood_clause, mood_unknown = or_(*parts), ~_any_tag()

    def count(*extra) -> int:
        q = select(func.count(Game.id)).select_from(Game).outerjoin(GameFacts, GameFacts.game_id == Game.id)
        q = q.join(Console, Console.id == Game.console_id).where(*where, *extra)
        return db.scalar(q) or 0

    if players is not None:
        unknown["players"] = count(players_unknown, *([mood_clause] if mood_clause is not None else []))
        where.append(players)
    if mood_clause is not None:
        unknown["mood"] = count(mood_unknown)
        where.append(mood_clause)
    return where, unknown


def query(where: list):
    return (
        select(Game, Console, GameFacts, score_column().label("score"))
        .outerjoin(GameFacts, GameFacts.game_id == Game.id)
        .join(Console, Console.id == Game.console_id)
        .where(*where)
    )


def count_of(db: Session, where: list) -> int:
    q = select(func.count(Game.id)).select_from(Game).outerjoin(GameFacts, GameFacts.game_id == Game.id)
    return db.scalar(q.join(Console, Console.id == Game.console_id).where(*where)) or 0


def best_first(where: list, offset: int, limit: int):
    s = score_column()
    return query(where).order_by(s.is_(None), s.desc(), Game.sort_title, Game.id).offset(offset).limit(limit)


def one_at_random(where: list, leave_out: list[int]):
    extra = [~Game.id.in_(leave_out)] if leave_out else []
    return query([*where, *extra]).order_by(func.random()).limit(1)


def tags_of(db: Session, game_ids: list[int]) -> dict[int, dict[str, list[str]]]:
    out: dict[int, dict[str, list[str]]] = {gid: {"genre": [], "theme": []} for gid in game_ids}
    if not game_ids:
        return out
    rows = db.execute(
        select(GameTag.game_id, GameTag.kind, GameTag.name)
        .where(GameTag.game_id.in_(game_ids), GameTag.kind.in_(("genre", "theme")))
        .order_by(GameTag.name)
    )
    for gid, kind, name in rows:
        out[gid][kind].append(name)
    return out


def genre_counts(
    db: Session, user: User, have: str, others: list[int] | None = None
) -> list[tuple[str, int]]:
    """Every genre, with how many games it has among what the person (and
    anyone picking with them) can pick from (have), most first."""
    where = _have([user.id, *(others or [])], have)
    rows = db.execute(
        select(GameTag.name, func.count(GameTag.game_id))
        .join(Game, and_(Game.id == GameTag.game_id))
        .where(GameTag.kind == "genre", *where)
        .group_by(GameTag.name)
        .order_by(func.count(GameTag.game_id).desc(), GameTag.name)
    ).all()
    return [(n, c) for n, c in rows]


def ids_of(db: Session, seen: list[str]) -> list[int]:
    """The game ids of "console/game" slugs; ones that don't exist are skipped."""
    pairs = [tuple(s.split("/", 1)) for s in seen if s.count("/") == 1]
    if not pairs:
        return []
    rows = db.execute(
        select(Game.id)
        .join(Console, Console.id == Game.console_id)
        .where(or_(*[and_(Console.slug == c, Game.slug == g) for c, g in pairs]))
    )
    return [gid for (gid,) in rows]
