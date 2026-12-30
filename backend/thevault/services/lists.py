"""Ready-made lists: the best of each console, launch games, Japan only and
games for four players.

Every list is of games on the console lists here (listed, not unlicensed)
and shows one copy of each game per console: where IGDB says several
versions are one game (a Japanese and an American title, say), the one sold
in North America comes first, then Europe, then the first one loaded.

best    best score first (services/picking.py's blended IGDB score), only
        games at least `min_ratings` critics and players have rated. For
        the order only, every score is pulled harder toward the middle
        (picking.RANK_WEIGHT), counted by all its ratings, critics or not, so
        a few people's 95 doesn't top the list; the score shown stays the same.
launch  out on the console's first day in a region: the game's day there
        (services/facts.py, only when IGDB gives it to the day) is the
        console's launch day there, also known to the day. Never a guess
        from the year or the month.
japan   sold only in Japan: no North American or European version here, and
        no other version of the same IGDB game on the console that was.
four    four or more in the same room, by IGDB's exact counts
        (picking's "four").

`have` narrows any list to what this person (and the server) has, as on
What should we play?.

On All consoles (no console picked), a game on several consoles shows once,
on the console that had it first, and says the others (consoles_of).
Launch games stay one per console: each launch is its own.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import Integer, and_, column, exists, func, or_, select, table
from sqlalchemy.orm import Session, aliased

from ..models import (
    MARK_OWN,
    SERVER_OWNED,
    Console,
    Game,
    GameFacts,
    IgdbGame,
    IgdbMatch,
    IgdbRelated,
    LoadRun,
    Mark,
    ServerGame,
    User,
)
from . import igdb, picking, suggesting

KINDS = ("best", "launch", "japan", "four")
REGIONS = ("na", "eu", "jp")
# What the page offers for "at least this many ratings".
MIN_RATINGS = (0, 10, 25, 50, 100)


@dataclass
class Ask:
    kind: str = "best"
    console: str | None = None
    # launch: one region, or None for any of them.
    region: str | None = None
    min_ratings: int = 10
    have: str = "all"


def _day(column) -> object:
    return func.length(column) == 10


def launch_clause(region: str | None) -> object:
    """The game came out on the console's first day in that region (any
    region with None)."""
    parts = []
    for r in REGIONS if region is None else (region,):
        game_day = getattr(GameFacts, f"released_{r}")
        console_day = getattr(Console, f"released_{r}")
        parts.append(and_(_day(console_day), game_day == console_day))
    return or_(*parts)


def launched_in(f: GameFacts | None, c: Console) -> list[dict]:
    """The regions where this game was out on the console's first day."""
    if f is None:
        return []
    out = []
    for r in REGIONS:
        day = getattr(c, f"released_{r}")
        if day and len(day) == 10 and getattr(f, f"released_{r}") == day:
            out.append({"region": r, "day": day})
    return out


def _one_copy(owned_by: list[int] | None = None) -> object:
    """Leaves out a game when a preferred copy of the same IGDB game is on
    the same console (games IGDB never matched have no copies). With
    `owned_by` (What we have), only copies someone here has compete, so a
    game had only in its Japanese version still shows."""
    other, mine = aliased(GameFacts), aliased(Game)
    extra = []
    if owned_by is not None:
        extra.append(
            or_(
                exists().where(ServerGame.game_id == mine.id, ServerGame.status == SERVER_OWNED),
                exists().where(Mark.user_id.in_(owned_by), Mark.game_id == mine.id, Mark.status == MARK_OWN),
            )
        )
    before = or_(
        and_(mine.in_na.is_(True), Game.in_na.is_(False)),
        and_(
            mine.in_na == Game.in_na,
            or_(
                and_(mine.in_eu.is_(True), Game.in_eu.is_(False)),
                and_(mine.in_eu == Game.in_eu, mine.id < Game.id),
            ),
        ),
    )
    return ~exists().where(
        other.console_id == GameFacts.console_id,
        other.igdb_id == GameFacts.igdb_id,
        other.game_id != Game.id,
        mine.id == other.game_id,
        mine.listed.is_(True),
        mine.unlicensed.is_(False),
        before,
        *extra,
    )


def _japan_only() -> object:
    other, mine = aliased(GameFacts), aliased(Game)
    sold_elsewhere = exists().where(
        other.console_id == GameFacts.console_id,
        other.igdb_id == GameFacts.igdb_id,
        mine.id == other.game_id,
        mine.listed.is_(True),
        or_(mine.in_na.is_(True), mine.in_eu.is_(True)),
    )
    return and_(
        Game.in_jp.is_(True),
        Game.in_na.is_(False),
        Game.in_eu.is_(False),
        or_(GameFacts.game_id.is_(None), ~sold_elsewhere),
    )


def where_of(user: User, ask: Ask) -> list:
    us = picking._us(user, picking.Ask())
    where = picking._have(us, ask.have)
    where.append(Game.unlicensed.is_(False))
    if ask.console:
        where.append(Console.slug == ask.console)
    where.append(or_(GameFacts.game_id.is_(None), _one_copy(us if ask.have == "ours" else None)))
    if ask.kind == "best":
        rated = func.coalesce(GameFacts.critic_count, 0) + func.coalesce(GameFacts.user_count, 0)
        where.append(GameFacts.game_id.is_not(None))
        if ask.min_ratings > 0:
            where.append(rated >= ask.min_ratings)
        else:
            where.append(rated > 0)
    elif ask.kind == "launch":
        where.append(launch_clause(ask.region))
    elif ask.kind == "japan":
        where.append(_japan_only())
    elif ask.kind == "four":
        where.append(GameFacts.max_players >= 4)
    return where


# IGDB's ties that make two IGDB ids one game on another console, for All
# consoles: a port, a remaster, an edition. A remake is a new game of its
# own and stays apart. Remasters and editions always join; a port is asked
# first (HANDHELD_GAP, and no link may join games kept apart).
SAME_GAME = ("port", "remaster", "edition_of")
# IGDB also ties many ports to their game with "parent" (parent_game), which
# it uses for DLC and expansions too. A parent link makes one game only when
# both have the same name once tidied (igdb.match_key, then loose_key) and no
# link says the copy is a remake, DLC or bundle of it (NOT_THE_SAME).
# Chrono Trigger on PlayStation (parent: SNES) joins; Metal Gear Solid 3:
# Subsistence (parent: Snake Eater) has its own name and stays its own.
PARENT = "parent"
NOT_THE_SAME = ("remake", "dlc", "bundle")
_LINKS = (*SAME_GAME, PARENT, *NOT_THE_SAME)
# A port or same-name parent link between a copy only on handhelds and one
# on home consoles (an add-on counts as home) joins them only when their
# first years here are HANDHELD_GAP or more apart, both known: Chrono Trigger
# on the DS (2008, SNES 1995) is the same game, while SSX Tricky on the Game
# Boy Advance, out the same year as on the PlayStation 2, is another game by
# another studio (IGDB calls it both a port and a child of the PS2 one).
# Each side is everything the links before it joined it to (_Groups), so a
# parent with no copy here is judged by the copies its ports have; handheld
# copies already on the home side don't count, and a side with a hybrid
# (Switch) on it is left alone. Game Gear and Master System share their
# hardware, so their copies join as any other.
HANDHELD_GAP = 3
_HOME_KINDS = frozenset({"home", "add-on"})
# Why an asked link was kept apart (Families.kept_apart).
KEPT_HANDHELD = "handheld"
KEPT_CHAIN = "would join games kept apart"
KEPT_NOT_SAME = "also a remake, DLC or bundle"
KEPT_TWO_HOMES = "would join two home games"
# How many of a link's two ends are only on handhelds -> its step.
_ASKED_ORDER = {0: 0, 2: 1, 1: 2}
_SAME_HARDWARE = (frozenset({"gg"}), frozenset({"sms"}))

# One copy in the library: its console's slug and kind, and its first year
# there (None when unknown).
_Copy = tuple[str, str, int | None]


@dataclass(frozen=True)
class _Copies:
    """Some copies taken together: their consoles, their kinds, and the
    first year among them (None when no copy has one)."""

    consoles: frozenset[str]
    kinds: frozenset[str]
    year: int | None


def _summed(copies: list[_Copy], kinds: frozenset[str] | None = None) -> _Copies | None:
    """The copies (only those of these kinds, if given) as one _Copies, or
    None when there are none."""
    picked = [c for c in copies if kinds is None or c[1] in kinds]
    if not picked:
        return None
    years = [y for _, _, y in picked if y]
    return _Copies(
        frozenset(s for s, _, _ in picked), frozenset(k for _, k, _ in picked), min(years) if years else None
    )


def _handheld_apart(one: list[_Copy], other: list[_Copy]) -> bool:
    """Whether a parent link between these two sides stays unjoined
    (HANDHELD_GAP)."""
    for hand_side, home_side in ((one, other), (other, one)):
        hand = _summed(hand_side)
        if hand is None or hand.kinds != {"handheld"}:
            continue
        everything = _summed(home_side)
        home = _summed(home_side, _HOME_KINDS)
        if home is None or (everything is not None and "hybrid" in everything.kinds):
            continue
        if hand.consoles <= _SAME_HARDWARE[0] and home.consoles <= _SAME_HARDWARE[1]:
            return False
        if hand.year is None or home.year is None:
            return True
        return abs(hand.year - home.year) < HANDHELD_GAP
    return False


class _Groups:
    """Which IGDB games the links so far put together (union-find), to keep
    a parent link from joining two games that must stay apart through a
    third one. A family is always inside one group, so two games in
    different groups are never in one family."""

    def __init__(self) -> None:
        self.up: dict[int, int] = {}
        self.members: dict[int, set[int]] = {}

    def find(self, x: int) -> int:
        up = self.up
        top = x
        while up.get(top, top) != top:
            top = up[top]
        # Everything on the way now points straight at the top.
        while up.get(x, x) != top:
            up[x], x = top, up[x]
        return top

    def join(self, a: int, b: int) -> None:
        a, b = self.find(a), self.find(b)
        if a == b:
            return
        ma, mb = self.members.pop(a, {a}), self.members.pop(b, {b})
        if len(ma) < len(mb):
            a, b, ma, mb = b, a, mb, ma
        self.up[b] = a
        ma |= mb
        self.members[a] = ma

    def together(self, x: int) -> set[int]:
        """Every game in x's group."""
        top = self.find(x)
        return self.members.get(top, {top})

    def would_join(self, a: int, b: int, apart: dict[int, set[int]]) -> bool:
        """Whether joining a and b keeps every pair in apart in two groups."""
        a, b = self.find(a), self.find(b)
        if a == b:
            return True
        small, big = sorted((self.members.get(a, {a}), self.members.get(b, {b})), key=len)
        top = self.find(next(iter(big)))
        return not any(self.find(y) == top for x in small for y in apart.get(x, ()))


@dataclass(frozen=True)
class Families:
    # Each IGDB id here that is a port, remaster or edition of another: its
    # original. And each original's forms.
    root: dict[int, int]
    forms: dict[int, list[int]]
    # The asked links (ports and same-name parents) joined, as (copy,
    # original, kinds of link), and those kept apart, with why (a KEPT_
    # word). For checking the rule on real data (scripts in the shared notes).
    joined: tuple[tuple[int, int, str], ...]
    kept_apart: tuple[tuple[int, int, str, str], ...]
    # Which working-out this is, to tell a connection's table of them is
    # out of date (_family_table).
    number: int


_families_kept: dict[tuple, Families] = {}
_families_lock = threading.Lock()
_families_made = [0]


def families(db: Session) -> Families:
    """Each IGDB id that is a port, remaster or edition of another, with
    its original (followed up chains as suggesting does; a game that is a
    form of several stays its own). Worked out once while IGDB's links stay
    the same."""
    # Per kind, so a link that changes kind (a remake made a port) counts.
    links = db.execute(
        select(IgdbRelated.kind, func.count(), func.total(IgdbRelated.igdb_id * 7919 + IgdbRelated.other_id))
        .where(IgdbRelated.kind.in_(_LINKS))
        .group_by(IgdbRelated.kind)
        .order_by(IgdbRelated.kind)
    ).all()
    stamp = (
        str(db.get_bind().url),
        tuple(tuple(row) for row in links),
        db.scalar(select(func.count()).select_from(IgdbMatch)),
        db.scalar(select(func.max(LoadRun.id))),
        # The years and consoles the handheld rule reads (HANDHELD_GAP),
        # which the facts rebuild changes without a load run.
        tuple(
            db.execute(
                select(
                    func.count(GameFacts.year), func.total(GameFacts.year), func.total(GameFacts.console_id)
                )
            ).one()
        ),
    )
    with _families_lock:
        if stamp in _families_kept:
            return _families_kept[stamp]
    parents: dict[int, set[int]] = defaultdict(set)
    rows = db.execute(
        select(IgdbRelated.igdb_id, IgdbRelated.kind, IgdbRelated.other_id).where(
            IgdbRelated.kind.in_(_LINKS)
        )
    ).all()
    apart = {frozenset((a, b)) for a, kind, b in rows if kind in NOT_THE_SAME}
    groups = _Groups()
    # Each link as (copy, original). Remasters and editions join as they are.
    # Ports and same-name parents are asked, once per pair, with the kinds
    # of link IGDB gave the pair: IGDB's "port" also covers another game by
    # another studio, often beside a "parent" link.
    asked: dict[frozenset[int], tuple[int, int, set[str]]] = {}
    parent_rows: list[tuple[int, int]] = []
    for a, kind, b in rows:
        if a == b:
            continue
        if kind == "edition_of":
            parents[a].add(b)
            groups.join(a, b)
        elif kind == "remaster":
            parents[b].add(a)
            groups.join(a, b)
        elif kind == "port":
            asked.setdefault(frozenset((a, b)), (b, a, set()))[2].add("port")
        elif kind == PARENT:
            parent_rows.append((a, b))
    if parent_rows:
        # Every name, not a list of ids: there can be more parent links than
        # SQLite takes values in one question.
        wanted = {i for pair in parent_rows for i in pair}
        names = {
            i: igdb.loose_key(igdb.match_key(n))
            for i, n in db.execute(select(IgdbGame.id, IgdbGame.name))
            if i in wanted
        }
        for a, b in parent_rows:
            if names.get(a) and names.get(a) == names.get(b):
                asked.setdefault(frozenset((a, b)), (a, b, set()))[2].add(PARENT)
    joined: list[tuple[int, int, str]] = []
    kept_apart: list[tuple[int, int, str, str]] = []
    if asked:
        copies = _copies(db)
        never: dict[int, set[int]] = defaultdict(set)
        for x, y in apart:
            never[x].add(y)
            never[y].add(x)

        def handheld_only(x: int) -> bool:
            found = _summed(copies.get(x, []))
            return found is not None and found.kinds == {"handheld"}

        def side(x: int) -> list[_Copy]:
            return [c for i in groups.together(x) for c in copies.get(i, ())]

        # Home with home first, then handheld with handheld, then handheld
        # against the rest (_ASKED_ORDER), so each side is judged by what the
        # links before it let through. Ids only order the links of one step.
        order = sorted(
            asked.values(),
            key=lambda v: (_ASKED_ORDER[handheld_only(v[0]) + handheld_only(v[1])], v[0], v[1]),
        )
        for copy, original, kinds in order:
            how = ", ".join(sorted(kinds))
            apart_now = groups.find(copy) != groups.find(original)
            if frozenset((copy, original)) in apart:
                kept_apart.append((copy, original, how, KEPT_NOT_SAME))
            elif not groups.would_join(copy, original, never):
                kept_apart.append((copy, original, how, KEPT_CHAIN))
            elif apart_now and _handheld_apart(side(copy), side(original)):
                never[copy].add(original)
                never[original].add(copy)
                kept_apart.append((copy, original, how, KEPT_HANDHELD))
            elif (
                apart_now
                and (handheld_only(copy) or handheld_only(original))
                and _summed(side(copy), _HOME_KINDS)
                and _summed(side(original), _HOME_KINDS)
            ):
                # A handheld version already joined to one home game doesn't
                # bring another home game into it.
                kept_apart.append((copy, original, how, KEPT_TWO_HOMES))
            else:
                parents[copy].add(original)
                groups.join(copy, original)
                joined.append((copy, original, how))
    # Only the games here need a place in a family.
    here = set(db.scalars(select(IgdbMatch.igdb_id).distinct()))
    root = {k: v for k, v in suggesting._families(parents).items() if k != v and k in here}
    forms: dict[int, list[int]] = defaultdict(list)
    for k, v in root.items():
        forms[v].append(k)
    with _families_lock:
        _families_made[0] += 1
        found = Families(root, dict(forms), tuple(joined), tuple(kept_apart), _families_made[0])
        _families_kept.clear()
        _families_kept[stamp] = found
    return found


def _copies(db: Session) -> dict[int, list[_Copy]]:
    """Each IGDB game's copies in the library (_Copy)."""
    found: dict[int, list[_Copy]] = defaultdict(list)
    for i, slug, kind, year in db.execute(
        select(GameFacts.igdb_id, Console.slug, Console.kind, GameFacts.year).join(
            Console, Console.id == GameFacts.console_id
        )
    ):
        found[i].append((slug, kind, year or None))
    return dict(found)


FAMILIES = table("vault_families", column("igdb_id", Integer), column("root", Integer))


def _family_table(db: Session):
    """The ports and their originals as a table to join on, or None: a
    temporary table of this connection's, keyed so the join is a lookup,
    filled again when the families change. A request that saves nothing
    rolls the fill back, mark and all, so the next one fills it again."""
    found = families(db)
    if not found.root:
        return None
    mark = found.number
    conn = db.connection()
    conn.exec_driver_sql(
        "CREATE TEMP TABLE IF NOT EXISTS vault_families (igdb_id INTEGER PRIMARY KEY, root INTEGER NOT NULL)"
    )
    conn.exec_driver_sql("CREATE TEMP TABLE IF NOT EXISTS vault_families_made (mark INTEGER)")
    if conn.exec_driver_sql("SELECT mark FROM temp.vault_families_made").scalar() != mark:
        conn.exec_driver_sql("DELETE FROM temp.vault_families")
        conn.exec_driver_sql("DELETE FROM temp.vault_families_made")
        conn.exec_driver_sql(
            "INSERT INTO temp.vault_families (igdb_id, root) VALUES (?, ?)", list(found.root.items())
        )
        conn.exec_driver_sql("INSERT INTO temp.vault_families_made (mark) VALUES (?)", (mark,))
    return FAMILIES


def grouped(ask: Ask) -> bool:
    """A game shows once across consoles: All consoles, any list but launch games."""
    return ask.console is None and ask.kind != "launch"


def _first_copies(db: Session, where: list) -> object:
    """Only each game's first copy among the games the list has: on the
    console that had it first, then the lowest id. One game is an IGDB game
    with its ports, remasters and editions (families). Games IGDB never
    matched stand alone."""
    fam = _family_table(db)
    if fam is not None:
        key = func.coalesce(fam.c.root, GameFacts.igdb_id, -Game.id)
    else:
        key = func.coalesce(GameFacts.igdb_id, -Game.id)
    n = (
        func.row_number()
        .over(partition_by=key, order_by=(Console.released.is_(None), Console.released, Game.id))
        .label("n")
    )
    q = (
        select(Game.id.label("game_id"), n)
        .select_from(Game)
        .outerjoin(GameFacts, GameFacts.game_id == Game.id)
        .join(Console, Console.id == Game.console_id)
    )
    if fam is not None:
        q = q.outerjoin(fam, fam.c.igdb_id == GameFacts.igdb_id)
    ranked = q.where(*where).subquery()
    return Game.id.in_(select(ranked.c.game_id).where(ranked.c.n == 1))


def rows(db: Session, user: User, ask: Ask, offset: int, limit: int):
    where = where_of(user, ask)
    if grouped(ask):
        where = [*where, _first_copies(db, where)]
    q = picking.query(where)
    s = picking.score_column()
    if ask.kind == "launch":
        q = q.order_by(Console.released.is_(None), Console.released, Console.name, Game.sort_title, Game.id)
    elif ask.kind == "best":
        r = picking.rank_column()
        q = q.order_by(r.is_(None), r.desc(), s.desc(), Game.sort_title, Game.id)
    else:
        q = q.order_by(s.is_(None), s.desc(), Game.sort_title, Game.id)
    return db.execute(q.offset(offset).limit(limit)).all(), picking.count_of(db, where)


def consoles_of(db: Session, user: User, ask: Ask, igdb_ids: list[int]) -> dict[int, list[dict]]:
    """For All consoles: every console each of these IGDB games is on in
    this list, its ports, remasters and editions too (families), first one
    first, with that copy's page; each console once."""
    if not igdb_ids:
        return {}
    fam = families(db)
    root, forms = fam.root, fam.forms
    tops = {i: root.get(i, i) for i in igdb_ids}
    members = {m for t in tops.values() for m in (t, *forms.get(t, ()))}
    where = [*where_of(user, ask), GameFacts.igdb_id.in_(members)]
    found = db.execute(
        select(GameFacts.igdb_id, Console.slug, Console.name, Console.short_name, Game.slug)
        .select_from(Game)
        .join(GameFacts, GameFacts.game_id == Game.id)
        .join(Console, Console.id == Game.console_id)
        .where(*where)
        .order_by(Console.released.is_(None), Console.released, Game.id)
    ).all()
    by_top: dict[int, list[dict]] = {}
    for igdb_id, slug, name, short, game in found:
        on = by_top.setdefault(root.get(igdb_id, igdb_id), [])
        if all(c["slug"] != slug for c in on):
            on.append({"slug": slug, "name": name, "short_name": short, "game": game})
    return {i: by_top[t] for i, t in tops.items() if t in by_top}


def consoles(db: Session) -> list[Console]:
    """The consoles that have games on the lists, oldest first."""
    has_games = exists().where(Game.console_id == Console.id, Game.listed.is_(True))
    return list(
        db.scalars(
            select(Console)
            .where(has_games)
            .order_by(Console.released.is_(None), Console.released, Console.name)
        )
    )
