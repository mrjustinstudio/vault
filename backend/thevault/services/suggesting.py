"""Suggestions: "For you" (games someone here has, that you haven't played)
and "Worth looking for" (games nobody here has), each with the reason.

Worked out here, from the person's own ratings and Dropped games only:
nothing about anyone's taste leaves the server, and no outside service is
asked. A rating above 60 votes for what the game is (its series, developer,
genres and themes, and the games IGDB calls similar); a rating below 60, or
Dropped, votes against. Rarer things count for more: sharing a developer
says more than sharing the genre Platform. A game scores by what its own
features got, a little more when players rate it well.

Left out: games the person is playing, finished, dropped or played (and
other consoles' copies of those: the same IGDB game, a port, remake,
remaster or edition of it, or a game of the same name), and games they
said were not for them. With fewer than five ratings there isn't enough
to go on: the best-rated games come instead, and the answer says so.

With others (picking together, services/picking.py's people), a game has
to suit everyone whose taste is known: the score is the lowest of theirs,
never an average, so nobody gets a game they'd dislike. Someone else's
taste counts only if they share their ratings, and their ratings are never
named in a reason. Of the others, only what they own and have finished
leaves games out, as on "What should we play?" (their switch says so);
what they are playing, dropped or played counts only if they share their
ratings, and what they said was not for them never does.

One copy of each game is shown (the same IGDB game, or a port, remake,
remaster or edition of it): the one for the consoles the person has most
games on, then the best known, then the one sold in North America. And no
series takes more than SERIES_PER_PAGE places in any PAGE: the rest move
down, never out, so every page of the same list agrees."""

from __future__ import annotations

import math
import threading
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    HIDE_NOT_FOR_ME,
    MARK_OWN,
    SERVER_OWNED,
    Game,
    GameFacts,
    GameHide,
    GameTag,
    IgdbGame,
    IgdbMatch,
    IgdbRelated,
    LoadRun,
    Mark,
    Play,
    ServerGame,
    User,
)
from .picking import rank_column, score_column

# A rating's vote: 100 is +1, 60 is nothing, 20 is -1, 0 is -1.5.
MIDDLE, SPREAD = 60, 40
DROPPED_VOTE = -0.75
# How much each kind of likeness counts, before rarity.
KIND_WEIGHT = {"series": 2.0, "dev": 1.2, "genre": 0.5, "theme": 0.5}
SIMILAR_WEIGHT = 3.0
# A dislike says more than a like: what someone can't stand, they skip.
AGAINST = 2.0
# Fewer ratings than this: not enough to go on.
ENOUGH = 5
# The best-rated games, when there isn't enough: at least this many ratings on IGDB.
STARTER_COUNT = 10
# Statuses that say the person already played it (backlog is still to play).
PLAYED = ("playing", "finished", "dropped", "played")
KINDS = ("for_you", "worth")
# Spreading series out: at most this many of one series in each page.
PAGE = 24
SERIES_PER_PAGE = 3
# IGDB's ties that make two ids one game in another form.
SAME_GAME = ("port", "remake", "remaster", "edition_of", "parent")


@dataclass
class Index:
    """The catalog's likenesses, read once and kept until it changes."""

    features: dict[int, tuple[tuple[str, str], ...]]
    rarity: dict[tuple[str, str], float]
    igdb_of: dict[int, int]
    games_of: dict[int, list[int]]
    similar: dict[int, set[int]]
    # IGDB ids that are one game in another form: ports, remakes,
    # remasters, editions (IGDB gives each its own id).
    forms: dict[int, set[int]]
    # What says two games here are the same game: the IGDB name, and the
    # title without "The" (another console's copy of a game played).
    same: dict[int, tuple[str, ...]]
    quality: dict[int, int]
    # How many ratings IGDB has for each game (critics and players).
    known: dict[int, int]
    # The order before five ratings: quality, with a score from few ratings
    # counting for less (picking.rank_column).
    rank: dict[int, float] = field(default_factory=dict)
    # Each IGDB id's original: followed up through chains (a remaster of a
    # port of a game), stopping at a game that is a form of several (a
    # compilation remake of three games stays its own game).
    family: dict[int, int] = field(default_factory=dict)
    # 0 for a game sold in North America, 1 in Europe, else 2.
    region: dict[int, int] = field(default_factory=dict)
    console: dict[int, int] = field(default_factory=dict)


_cache: dict[tuple, Index] = {}
_lock = threading.Lock()


def _stamp(db: Session) -> tuple:
    return (
        str(db.get_bind().url),
        db.scalar(select(func.count()).select_from(GameTag)),
        db.scalar(select(func.count()).select_from(IgdbRelated)),
        db.scalar(select(func.count()).select_from(IgdbMatch)),
        db.scalar(select(func.max(IgdbMatch.igdb_id))),
        # A reading of the lists can rename games.
        db.scalar(select(func.max(LoadRun.id))),
        db.scalar(select(func.count()).select_from(Game)),
    )


def index(db: Session) -> Index:
    stamp = _stamp(db)
    with _lock:
        found = _cache.get(stamp)
        if found is not None:
            return found
    feats: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for game_id, kind, name in db.execute(
        select(GameTag.game_id, GameTag.kind, GameTag.name).where(GameTag.kind.in_(tuple(KIND_WEIGHT)))
    ):
        feats[game_id].append((kind, name))
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for fs in feats.values():
        for f in fs:
            counts[f] += 1
    total = max(len(feats), 1)
    rarity = {f: math.log(1 + total / n) for f, n in counts.items()}
    igdb_of: dict[int, int] = {}
    games_of: dict[int, list[int]] = defaultdict(list)
    for game_id, igdb_id in db.execute(select(IgdbMatch.game_id, IgdbMatch.igdb_id)):
        igdb_of[game_id] = igdb_id
        games_of[igdb_id].append(game_id)
    similar: dict[int, set[int]] = defaultdict(set)
    forms: dict[int, set[int]] = defaultdict(set)
    # What each IGDB id is a form of. A game's ports, remakes and remasters
    # point down to them; an edition, and a game with a parent, point up.
    parents: dict[int, set[int]] = defaultdict(set)
    for a, kind, b in db.execute(select(IgdbRelated.igdb_id, IgdbRelated.kind, IgdbRelated.other_id)):
        if a == b:
            continue
        if kind in ("port", "remake", "remaster"):
            parents[b].add(a)
        elif kind in ("edition_of", "parent"):
            parents[a].add(b)
        if kind == "similar":
            similar[a].add(b)
            similar[b].add(a)
        elif kind in SAME_GAME:
            forms[a].add(b)
            forms[b].add(a)
    family = _families(parents)
    names = {i: n.casefold() for i, n in db.execute(select(IgdbGame.id, IgdbGame.name))}
    same: dict[int, tuple[str, ...]] = {}
    console: dict[int, int] = {}
    region: dict[int, int] = {}
    for game_id, title, console_id, na, eu in db.execute(
        select(Game.id, Game.sort_title, Game.console_id, Game.in_na, Game.in_eu)
    ):
        console[game_id] = console_id
        region[game_id] = 0 if na else 1 if eu else 2
        name = names.get(igdb_of.get(game_id, -1))
        same[game_id] = (f"t:{title}", f"i:{name}") if name else (f"t:{title}",)
    score = score_column()
    quality: dict[int, int] = {}
    rank: dict[int, float] = {}
    known: dict[int, int] = {}
    for game_id, q, r, critics, players in db.execute(
        select(GameFacts.game_id, score, rank_column(), GameFacts.critic_count, GameFacts.user_count)
    ):
        if q is not None:
            quality[game_id] = int(q)
            rank[game_id] = float(r)
        known[game_id] = (critics or 0) + (players or 0)
    built = Index(
        features={g: tuple(fs) for g, fs in feats.items()},
        rarity=rarity,
        igdb_of=igdb_of,
        games_of=dict(games_of),
        similar=dict(similar),
        forms=dict(forms),
        same=same,
        quality=quality,
        rank=rank,
        known=known,
        region=region,
        console=console,
        family=family,
    )
    with _lock:
        _cache.clear()
        _cache[stamp] = built
    return built


@dataclass
class Taste:
    """One person's votes and what they add up to."""

    user_id: int
    rated: int = 0
    # game id -> vote, and the rating behind it (None for Dropped).
    votes: dict[int, float] = field(default_factory=dict)
    ratings: dict[int, int | None] = field(default_factory=dict)
    profile: dict[tuple[str, str], float] = field(default_factory=dict)
    # IGDB id of a game that is similar to a voted one -> the summed votes.
    near: dict[int, float] = field(default_factory=dict)

    @property
    def enough(self) -> bool:
        return self.rated >= ENOUGH


def vote_of(rating: int | None, status: str | None) -> float | None:
    if rating is not None:
        return max(-1.5, min(1.0, (rating - MIDDLE) / SPREAD))
    if status == "dropped":
        return DROPPED_VOTE
    return None


def taste_of(db: Session, ix: Index, user_id: int) -> Taste:
    taste = Taste(user_id)
    sums: dict[tuple[str, str], float] = defaultdict(float)
    seen: dict[tuple[str, str], int] = defaultdict(int)
    near: dict[int, float] = defaultdict(float)
    for game_id, rating, status in db.execute(
        select(Play.game_id, Play.rating, Play.status).where(Play.user_id == user_id)
    ):
        if rating is not None:
            taste.rated += 1
        vote = vote_of(rating, status)
        if not vote:
            continue
        taste.votes[game_id] = vote
        taste.ratings[game_id] = rating
        for f in ix.features.get(game_id, ()):
            sums[f] += vote
            seen[f] += 1
        igdb_id = ix.igdb_of.get(game_id)
        for other in ix.similar.get(igdb_id, ()) if igdb_id else ():
            near[other] += vote
    # The average vote, counting for more the more games say it, but not
    # by as many: forty Mario games don't drown out every dislike.
    taste.profile = {f: v / seen[f] * math.log(1 + seen[f]) for f, v in sums.items()}
    taste.near = dict(near)
    return taste


def fit(ix: Index, taste: Taste, game_id: int) -> float:
    """How well one game suits one person's taste: above 0 suits them."""
    feats = ix.features.get(game_id, ())
    total = 0.0
    if feats and taste.profile:
        got = sum(
            _against(taste.profile.get(f, 0.0) * ix.rarity.get(f, 0.0) * KIND_WEIGHT[f[0]]) for f in feats
        )
        total += got / math.sqrt(len(feats))
    igdb_id = ix.igdb_of.get(game_id)
    if igdb_id and taste.near:
        total += _against(SIMILAR_WEIGHT * taste.near.get(igdb_id, 0.0))
    return total


def _against(part: float) -> float:
    return part * AGAINST if part < 0 else part


def _well_liked(ix: Index, game_id: int) -> float:
    q = ix.quality.get(game_id)
    if q is None:
        return 0.5
    return max(0.0, min(1.25, (q - 50) / 40))


def reason(db: Session, ix: Index, taste: Taste, game_id: int) -> dict | None:
    """Which of the person's own high ratings this game is most like, and
    what they share. Only their own ratings are ever named."""
    feats = set(ix.features.get(game_id, ()))
    igdb_id = ix.igdb_of.get(game_id)
    best = None
    for voted, vote in taste.votes.items():
        if vote <= 0 or taste.ratings.get(voted) is None:
            continue
        shared = [
            (ix.rarity.get(f, 0.0) * KIND_WEIGHT[f[0]], f) for f in feats & set(ix.features.get(voted, ()))
        ]
        similar = bool(igdb_id) and igdb_id in ix.similar.get(ix.igdb_of.get(voted, -1), ())
        weight = sum(w for w, _ in shared) + (SIMILAR_WEIGHT if similar else 0.0)
        if weight <= 0:
            continue
        top = max(shared)[1] if shared else None
        why, name = ("similar", None) if similar else (top[0], top[1])
        score = weight * vote
        if best is None or score > best[0]:
            best = (score, voted, why, name)
    if best is None:
        return None
    _, voted, why, name = best
    g = db.get(Game, voted)
    return {
        "kind": "rated",
        "rating": taste.ratings[voted],
        "game": {"slug": g.slug, "title": g.title, "variant": g.variant, "console": g.console_id},
        "why": why,
        "name": name,
    }


@dataclass
class Answer:
    kind: str
    enough: bool
    rated: int
    # (game id, score), best first.
    games: list[tuple[int, float]]
    tastes: list[Taste]
    index: Index
    # The others whose taste counted.
    counted: list[int]


def suggest(db: Session, user: User, kind: str, others: list[int] | None = None) -> Answer:
    """Every suggestion of this kind for this person (and the others
    picking with them), best first."""
    ix = index(db)
    group = [user.id, *(others or [])]
    me = taste_of(db, ix, user.id)
    tastes = [me]
    counted = []
    for other in others or []:
        person = db.get(User, other)
        if person is None or not person.shares_ratings:
            continue
        t = taste_of(db, ix, other)
        if t.enough:
            tastes.append(t)
            counted.append(other)
    known = [t for t in tastes if t.enough]

    have = set(
        db.scalars(select(Mark.game_id).where(Mark.user_id.in_(group), Mark.status == MARK_OWN))
    ) | set(db.scalars(select(ServerGame.game_id).where(ServerGame.status == SERVER_OWNED)))
    # Mine: everything played. The others': only finished, as their switch
    # says, unless they share their ratings.
    sharing = [o for o in others or [] if (p := db.get(User, o)) is not None and p.shares_ratings]
    played = set(
        db.scalars(
            select(Play.game_id).where(
                Play.status.in_(PLAYED),
                Play.user_id.in_([user.id, *sharing])
                | ((Play.user_id.in_(others or [])) & (Play.status == "finished")),
            )
        )
    )
    # Another console's copy of a game played counts as played.
    played_igdb = {ix.igdb_of[g] for g in played if g in ix.igdb_of}
    played_igdb |= {f for i in list(played_igdb) for f in ix.forms.get(i, ())}
    played_same = {key for g in played for key in ix.same.get(g, ())}
    # Not for me is private to each person: only mine counts.
    hidden = set(
        db.scalars(
            select(GameHide.game_id).where(GameHide.user_id == user.id, GameHide.kind == HIDE_NOT_FOR_ME)
        )
    )

    if kind == "for_you":
        # Already game ids: no query, so no limit on how many.
        pool = set(have)
    else:
        pool = (
            set(db.scalars(select(Game.id).where(Game.listed.is_(True), Game.unlicensed.is_(False)))) - have
        )

    out: list[tuple[int, float]] = []
    for game_id in pool:
        if game_id in played or game_id in hidden:
            continue
        igdb_id = ix.igdb_of.get(game_id)
        if igdb_id is not None and igdb_id in played_igdb:
            continue
        if any(key in played_same for key in ix.same.get(game_id, ())):
            continue
        if known:
            fits = [fit(ix, t, game_id) for t in known]
            low = min(fits)
            if low <= 0:
                continue
            out.append((game_id, low * (0.75 + 0.25 * _well_liked(ix, game_id))))
        else:
            q = ix.quality.get(game_id)
            if q is not None and ix.known.get(game_id, 0) >= STARTER_COUNT:
                out.append((game_id, ix.rank.get(game_id, float(q))))
    out.sort(key=lambda x: (-x[1], x[0]))
    consoles = dict(
        db.execute(
            select(Game.console_id, func.count())
            .join(Mark, Mark.game_id == Game.id)
            .where(Mark.user_id == user.id, Mark.status == MARK_OWN)
            .group_by(Game.console_id)
        ).all()
    )
    out = spread(ix, one_copy(ix, out, consoles))
    return Answer(kind, bool(known), me.rated, out, tastes, ix, counted)


def _families(parents: dict[int, set[int]]) -> dict[int, int]:
    """Each IGDB id that is a form of another, mapped to its original:
    followed up while there is exactly one game it is a form of. A game that
    is a form of several (a compilation remake) stays its own, so it never
    joins two series games together."""
    out: dict[int, int] = {}
    # Walked with a list, not by calling itself, and each answer is kept,
    # so a long chain or many shared forms costs one visit per game.
    for start in parents:
        if start in out:
            continue
        on_path = {start}
        stack = [(start, iter(parents[start]), set())]
        while stack:
            at, ups, found = stack[-1]
            up = next(ups, None)
            if up is not None:
                if up in out:
                    found.add(out[up])
                elif up in on_path or not parents.get(up):
                    # An original, or back round a loop of forms.
                    found.add(up)
                else:
                    on_path.add(up)
                    stack.append((up, iter(parents[up]), set()))
                continue
            stack.pop()
            on_path.discard(at)
            # Several parents count as one when they all lead to the same
            # original (a remaster listed under a game and its port).
            found.discard(at)
            out[at] = next(iter(found)) if len(found) == 1 else at
            if stack:
                stack[-1][2].add(out[at])
    return out


def _family(ix: Index, game_id: int) -> tuple:
    igdb_id = ix.igdb_of.get(game_id)
    if igdb_id is None:
        return ("g", game_id)
    return ("i", ix.family.get(igdb_id, igdb_id))


def one_copy(ix: Index, ranked: list[tuple[int, float]], consoles: dict[int, int]) -> list[tuple[int, float]]:
    """One game per IGDB game and its forms, at the place of its best copy:
    the copy for the consoles the person has most games on, then the best
    known, then one sold in North America (then Europe), then the lowest id."""
    families: dict[tuple, list[tuple[int, float]]] = {}
    order: list[tuple] = []
    for game_id, score in ranked:
        key = _family(ix, game_id)
        if key not in families:
            families[key] = []
            order.append(key)
        families[key].append((game_id, score))

    def preference(item: tuple[int, float]) -> tuple:
        g = item[0]
        return (-consoles.get(ix.console.get(g, -1), 0), -ix.known.get(g, 0), ix.region.get(g, 2), g)

    out = []
    for key in order:
        members = families[key]
        best = min(members, key=preference)
        out.append((best[0], members[0][1]))
    return out


def _series(ix: Index, game_id: int) -> str | None:
    return next((name for kind, name in ix.features.get(game_id, ()) if kind == "series"), None)


def spread(ix: Index, ranked: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """The same games, with no series taking more than SERIES_PER_PAGE
    places in any PAGE: the rest move down to the next page with room,
    never out. Worked out on the whole list, so every page agrees."""
    out: list[tuple[int, float]] = []
    waiting: list[tuple[int, float]] = []
    rest = iter(ranked)
    done = False
    while not done or waiting:
        page: list[tuple[int, float]] = []
        count: dict[str, int] = defaultdict(int)
        kept: list[tuple[int, float]] = []
        for item in waiting:
            s = _series(ix, item[0])
            if len(page) < PAGE and (s is None or count[s] < SERIES_PER_PAGE):
                page.append(item)
                if s is not None:
                    count[s] += 1
            else:
                kept.append(item)
        waiting = kept
        while len(page) < PAGE and not done:
            item = next(rest, None)
            if item is None:
                done = True
                break
            s = _series(ix, item[0])
            if s is None or count[s] < SERIES_PER_PAGE:
                page.append(item)
                if s is not None:
                    count[s] += 1
            else:
                waiting.append(item)
        if done and len(page) < PAGE:
            # Nothing else is left: what waited fills the page in order.
            room = PAGE - len(page)
            page, waiting = page + waiting[:room], waiting[room:]
        out.extend(page)
    return out
