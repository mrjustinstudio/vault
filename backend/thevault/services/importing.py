"""Bringing a person's games over from another app. The rules: show what each
row matched before anything is added, add only what the person confirms and only
to their own list, make a backup first, and never make doubles.

The first way in is a CSV file: The Vault's own (the one "Export my list"
writes), or one made by another app with at least a name and a platform
column, such as Playnite's. Each row is matched to one game here: by
platform, then by name the way IGDB names are matched. Rows that fit more
than one game are left for the person to choose; nothing is saved until
they confirm, and then only on their own profile.

Nothing here talks to another server, and nothing starts by itself: a game
marked "want" by an import isn't sent to Requestarr.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    FORM_FILE,
    FORM_SHELF,
    FORMS,
    MARK_OWN,
    MARK_WANT,
    PLAY_STATUSES,
    Console,
    Game,
    Mark,
    Play,
    User,
)
from ..text import name_key
from ..words import keep
from . import requesting
from .igdb import game_titles, loose_key, match_key

# A CSV this big is about 100,000 games; bigger is not a game list.
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 50_000
# How many games a row that fits several offers to choose from.
MAX_OPTIONS = 8
# Ids per IN (...) query: SQLite takes at most 32,766 values in one.
CHUNK = 5000
# The earliest start or finish day, the same as the play buttons allow (api/marks.py).
FIRST_DAY = date(1950, 1, 1)

# The Vault's own columns, in the order "Export my list" writes them.
COLUMNS = ("platform", "name", "variant", "mark", "play_status", "started_on", "finished_on", "form")

# Other names for each column, as other apps write them (compared in lower case).
_HEADERS = {
    "platform": ("platform", "platforms", "console", "system", "platform name"),
    "name": ("name", "title", "game", "game name"),
    "variant": ("variant", "version"),
    "mark": ("mark", "list", "own/want"),
    "play_status": (
        "play_status",
        "play status",
        "status",
        "completionstatus",
        "completion status",
        "progress",
        "game progress",
    ),
    "started_on": ("started_on", "started on", "started"),
    "finished_on": ("finished_on", "finished on", "finished"),
    "form": ("form", "format", "copy", "physical or digital"),
}

_MARKS = {
    MARK_OWN: ("own", "owned", "have", "mine", "collection", "yes", "true", "1"),
    MARK_WANT: ("want", "wanted", "wishlist", "wish list", "wish"),
}
# Play status words from The Vault, Playnite (its default names), RomM and
# LaunchBox, folded to ours.
_PLAYS = {
    "playing": ("playing", "now playing", "now_playing", "in progress"),
    "finished": ("finished", "beaten", "completed", "completed_100", "complete", "100%", "done"),
    "backlog": ("backlog", "backlogged", "not played", "plan to play", "unplayed"),
    "dropped": ("dropped", "abandoned", "retired", "never_playing", "never playing", "won't play"),
}
# Words that say a game was started or played, but none of ours means that:
# Playnite's "Played" and "On Hold", RomM's "incomplete". Backlog would say the
# game is still to be played, so the game comes with no play status.
_NO_STATUS = frozenset({"played", "on hold", "incomplete"})
# How someone has a game they own: the cartridge or disc, or a file.
_FORMS = {
    FORM_SHELF: ("shelf", "cartridge", "cart", "disc", "disk", "physical", "boxed", "loose", "on the shelf"),
    FORM_FILE: ("file", "rom", "iso", "digital", "a file", "download"),
}
_FORM_OF = {w: f for f, words in _FORMS.items() for w in words}
_MARK_OF = {w: m for m, words in _MARKS.items() for w in words}
_PLAY_OF = {w: p for p, words in _PLAYS.items() for w in words}

# Words other apps put before a console's name ("Sony PlayStation", "Sega Genesis").
_MAKERS = frozenset(
    "atari bandai bally coleco commodore fairchild magnavox mattel microsoft nec nintendo "
    "panasonic philips sega snk sony tiger".split()
)
# Other names for consoles that the names here don't cover (keys as name_key gives them).
_PLATFORM_ALIASES = {
    "famicom": "nes",
    "nintendo famicom": "nes",
    "super famicom": "snes",
    "super nintendo": "snes",
    "psx": "ps1",
    "ps one": "ps1",
    "playstation 1": "ps1",
    "genesis": "md",
    "megadrive": "md",
    "mega drive": "md",
    "genesis slash megadrive": "md",
    "sega cd": "megacd",
    "segacd": "megacd",
    "pc engine": "pcengine",
    "turbografx 16": "pcengine",
    "turbografx cd": "pcecd",
    "pc engine cd": "pcecd",
    "neo geo": "neogeo",
    "neogeo": "neogeo",
    "nds": "nds",
    "ds": "nds",
    "3ds": "n3ds",
    "nintendo 3ds": "n3ds",
    "vita": "psvita",
    "playstation vita": "psvita",
    "master system": "sms",
    "mark iii": "sms",
    "game and watch": "gameandwatch",
    "virtual boy": "vboy",
    "wonderswan": "ws",
    "wonderswan color": "wsc",
    "x360": "xbox360",
    "xbox 360": "xbox360",
    "xbox one": "xboxone",
}
# A (USA), [!] or (Rev 1) at the end of a file-style name.
_TAGS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]\s*$")
# Characters a spreadsheet treats as the start of a formula.
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


class ListError(ValueError):
    """The file can't be read as a game list. Its text is a sentence for the person (words.tr)."""


@dataclass
class Row:
    line: int
    platform: str
    name: str
    variant: str = ""
    mark: str | None = None
    # For "own": shelf, file, or None when the file doesn't say.
    form: str | None = None
    play: str | None = None
    # The play status as the file wrote it, when it came without one (_NO_STATUS).
    said: str | None = None
    started_on: str | None = None
    finished_on: str | None = None
    # matched | choose | not_found | skipped
    state: str = "not_found"
    reason: str | None = None
    game_ids: list[int] = field(default_factory=list)


def _decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ListError(keep("That file is too big to be a game list."))
    for coding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(coding)
        except UnicodeDecodeError:
            continue
    raise ListError(
        keep("That file isn't a CSV file The Vault can read. Save it as CSV (UTF-8) and try again.")
    )


def _dialect(text: str):
    head = text[:4096]
    try:
        return csv.Sniffer().sniff(head.splitlines()[0] if head else "", delimiters=",;\t")
    except (csv.Error, IndexError):
        return csv.excel


def _plain_cell(value: str | None) -> str:
    """A cell as written, without the ' that keeps a spreadsheet from running it."""
    value = (value or "").strip()
    if len(value) > 1 and value[0] == "'" and value[1] in _FORMULA:
        value = value[1:]
    return value[:500]


def safe_cell(value: str | None) -> str:
    """A cell to write: one starting like a formula gets a ' in front, which
    the import takes off again."""
    value = value or ""
    return "'" + value if value.startswith(_FORMULA) else value


def _columns(header: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for i, cell in enumerate(header):
        key = cell.strip().lstrip("\ufeff").lower()
        for column, names in _HEADERS.items():
            if key in names and column not in found:
                found[column] = i
    return found


def _day(value: str) -> str | None:
    value = value.strip()[:10]
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def read_rows(data: bytes) -> list[Row]:
    """The rows of a CSV game list, not yet matched."""
    text = _decode(data)
    reader = csv.reader(io.StringIO(text, newline=""), _dialect(text))
    try:
        header = next(reader)
    except StopIteration:
        raise ListError(keep("That file is empty.")) from None
    except csv.Error:
        raise ListError(
            keep("That file isn't a CSV file The Vault can read. Save it as CSV (UTF-8) and try again.")
        ) from None
    cols = _columns(header)
    if "name" not in cols or "platform" not in cols:
        raise ListError(
            keep(
                "The file needs a column for the game's name and one for its platform. See the example file."
            )
        )
    has_mark = "mark" in cols
    rows: list[Row] = []
    try:
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue
            if len(rows) >= MAX_ROWS:
                raise ListError(keep("That file has too many rows. Split it into smaller files."))

            def cell(column: str, cells=cells) -> str:
                i = cols.get(column)
                return _plain_cell(cells[i]) if i is not None and i < len(cells) else ""

            row = Row(
                line=reader.line_num, platform=cell("platform"), name=cell("name"), variant=cell("variant")
            )
            mark_word = cell("mark").lower()
            if not has_mark:
                # A list from another app (RomM, Playnite) is the game files
                # the person has.
                row.mark = MARK_OWN
                # Unless its own form column says otherwise.
                row.form = _FORM_OF.get(cell("form").lower(), FORM_FILE)
            elif mark_word:
                row.mark = _MARK_OF.get(mark_word)
                if row.mark is None:
                    row.reason = "mark"
                elif row.mark == MARK_OWN:
                    # A word this doesn't know says nothing: the game still comes.
                    row.form = _FORM_OF.get(cell("form").lower())
            play_word = cell("play_status").lower()
            if play_word in _NO_STATUS:
                row.said = cell("play_status")
                row.reason = row.reason or "no_status"
            elif play_word:
                row.play = _PLAY_OF.get(play_word)
                if row.play is None and row.reason is None:
                    row.reason = "play"
            if row.play:
                row.started_on = _day(cell("started_on"))
                row.finished_on = _day(cell("finished_on"))
            if not row.name or not row.platform:
                row.state, row.reason = "skipped", "empty"
            elif row.mark is None and row.play is None:
                reason = row.reason if row.reason not in (None, "no_status") else "nothing"
                row.state, row.reason = "skipped", reason
            rows.append(row)
    except csv.Error:
        raise ListError(
            keep("That file isn't a CSV file The Vault can read. Save it as CSV (UTF-8) and try again.")
        ) from None
    return rows


class Platforms:
    """Console names as other apps write them, to the consoles here."""

    def __init__(self, consoles: list[Console]):
        self.by_key: dict[str, set[int]] = defaultdict(set)
        by_slug = {c.slug: c.id for c in consoles}
        for c in consoles:
            names = {c.slug, c.name, c.short_name, *c.name.split(" / ")}
            names |= {f"{c.maker_name} {n}" for n in list(names) if c.maker_name}
            for n in names:
                if name_key(n):
                    self.by_key[name_key(n)].add(c.id)
        for alias, slug in _PLATFORM_ALIASES.items():
            if slug in by_slug:
                self.by_key[alias].add(by_slug[slug])

    def find(self, text: str) -> int | None:
        # Playnite writes several platforms in one cell, comma-separated.
        for part in [text, *text.split(",")]:
            key = name_key(part)
            ids = self.by_key.get(key)
            if not ids:
                words = key.split()
                while len(words) > 1 and words[0] in _MAKERS:
                    words = words[1:]
                ids = self.by_key.get(" ".join(words))
            if ids and len(ids) == 1:
                return next(iter(ids))
        return None


class Names:
    """The games on one console, by the keys their names match on."""

    def __init__(self, games: list[Game]):
        self.exact: dict[str, set[int]] = defaultdict(set)
        self.loose: dict[str, set[int]] = defaultdict(set)
        self.variant: dict[int, str] = {}
        for g in games:
            self.variant[g.id] = (g.variant or "").casefold()
            for t in game_titles(g):
                k = match_key(t)
                if k:
                    self.exact[k].add(g.id)
                    self.loose[loose_key(k)].add(g.id)

    def find(self, name: str) -> set[int]:
        tries = [name]
        bare = name
        while _TAGS.search(bare):
            bare = _TAGS.sub("", bare)
        if bare and bare != name:
            tries.append(bare)
        for t in tries:
            k = match_key(t)
            if k and self.exact.get(k):
                return self.exact[k]
        for t in tries:
            k = match_key(t)
            if k and self.loose.get(loose_key(k)):
                return self.loose[loose_key(k)]
        return set()


def match(db: Session, rows: list[Row]) -> None:
    """Fill in each row's state and game ids."""
    consoles = list(db.scalars(select(Console)))
    platforms = Platforms(consoles)
    wanted: dict[int, list[Row]] = defaultdict(list)
    for row in rows:
        if row.state == "skipped":
            continue
        console_id = platforms.find(row.platform)
        if console_id is None:
            row.state, row.reason = "not_found", "platform"
            continue
        wanted[console_id].append(row)
    for console_id, these in wanted.items():
        names = Names(
            list(db.scalars(select(Game).where(Game.console_id == console_id, Game.listed.is_(True))))
        )
        for row in these:
            ids = names.find(row.name)
            if row.variant and len(ids) > 1:
                same = {i for i in ids if names.variant[i] == row.variant.casefold()}
                ids = same or ids
            if not ids:
                row.state, row.reason = "not_found", "name"
            elif len(ids) == 1:
                row.state = "matched"
                row.game_ids = list(ids)
            else:
                row.state = "choose"
                row.game_ids = sorted(ids)[:MAX_OPTIONS]


def chunks(ids) -> list[list[int]]:
    """Ids in pieces small enough for one SQLite IN (...)."""
    ids = sorted(ids)
    return [ids[i : i + CHUNK] for i in range(0, len(ids), CHUNK)]


def game_info(db: Session, ids: set[int]) -> dict[int, dict]:
    out = {}
    rows = []
    for part in chunks(ids):
        rows += db.execute(
            select(Game, Console).join(Console, Console.id == Game.console_id).where(Game.id.in_(part))
        ).all()
    for g, c in rows:
        out[g.id] = {
            "id": g.id,
            "console": c.slug,
            "console_name": c.name,
            "slug": g.slug,
            "title": g.title,
            "variant": g.variant,
            "regions": g.regions,
        }
    return out


@dataclass
class Item:
    game_id: int
    mark: str | None
    play: str | None
    started_on: date | None = None
    finished_on: date | None = None
    form: str | None = None


def save(db: Session, user: User, items: list[Item]) -> dict:
    """Add the chosen games to this person's own marks and play status.
    Safe to repeat: a game already marked isn't marked twice. What the person
    set here wins over the file, except that "own" replaces "want" (they got
    it). Returns how many games got something new ("saved"), already had it
    all ("same"), or kept the person's own, different answer ("kept")."""
    counts = {"saved": 0, "same": 0, "kept": 0}
    ids = {i.game_id for i in items}
    real = {gid for part in chunks(ids) for gid in db.scalars(select(Game.id).where(Game.id.in_(part)))}
    # All of this person's, read once: no IN (...) as long as the file.
    marks = {m.game_id: m for m in db.scalars(select(Mark).where(Mark.user_id == user.id))}
    plays = {p.game_id: p for p in db.scalars(select(Play).where(Play.user_id == user.id))}
    last_day = date.today() + timedelta(days=1)

    def day(value: date | None) -> date | None:
        return value if value is not None and FIRST_DAY <= value <= last_day else None

    seen: set[int] = set()
    for item in items:
        if item.game_id not in real or item.game_id in seen:
            continue
        seen.add(item.game_id)
        outcomes = set()
        if item.mark in (MARK_OWN, MARK_WANT):
            row = marks.get(item.game_id)
            form = item.form if item.mark == MARK_OWN and item.form in FORMS else None
            if row is None:
                db.add(Mark(user_id=user.id, game_id=item.game_id, status=item.mark, form=form))
                outcomes.add("saved")
            elif row.status == item.mark:
                if form and row.form is None:
                    # The file says how, where the person hadn't.
                    row.form = form
                    outcomes.add("saved")
                elif form and row.form != form:
                    outcomes.add("kept")
                else:
                    outcomes.add("same")
            elif row.status == MARK_WANT and item.mark == MARK_OWN:
                # As the I own this button does: take back a request still
                # waiting in Requestarr, and forget it here.
                requesting.cancel(user, row)
                row.request_id = row.request_status = row.request_note = None
                row.status = MARK_OWN
                row.form = form
                outcomes.add("saved")
            else:
                outcomes.add("kept")
        if item.play in PLAY_STATUSES:
            row = plays.get(item.game_id)
            if row is None:
                started, finished = day(item.started_on), day(item.finished_on)
                if started and finished and finished < started:
                    started = finished = None
                db.add(
                    Play(
                        user_id=user.id,
                        game_id=item.game_id,
                        status=item.play,
                        started_on=started,
                        finished_on=finished,
                    )
                )
                outcomes.add("saved")
            elif row.status == item.play:
                outcomes.add("same")
            else:
                outcomes.add("kept")
        for result in ("saved", "kept", "same"):
            if result in outcomes:
                counts[result] += 1
                break
    db.commit()
    return counts


def export_rows(db: Session, user: User) -> list[list[str]]:
    """This person's marks and play status as rows of The Vault's own CSV."""
    rows = {m.game_id: m for m in db.scalars(select(Mark).where(Mark.user_id == user.id))}
    marks = {gid: m.status for gid, m in rows.items()}
    plays = {p.game_id: p for p in db.scalars(select(Play).where(Play.user_id == user.id))}
    ids = set(marks) | set(plays)
    if not ids:
        return []
    found = db.execute(
        select(Game, Console)
        .join(Console, Console.id == Game.console_id)
        .where(Game.id.in_(ids))
        .order_by(Console.released.is_(None), Console.released, Console.name, Game.sort_title, Game.id)
    ).all()
    out = []
    for g, c in found:
        p = plays.get(g.id)
        out.append(
            [
                safe_cell(c.name),
                safe_cell(g.title),
                safe_cell(g.variant or ""),
                marks.get(g.id, ""),
                p.status if p else "",
                p.started_on.isoformat() if p and p.started_on else "",
                p.finished_on.isoformat() if p and p.finished_on else "",
                (rows[g.id].form or "") if g.id in rows and rows[g.id].status == MARK_OWN else "",
            ]
        )
    return out


def to_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(COLUMNS)
    w.writerows(rows)
    return buf.getvalue()


# The example file: a few well-known games, each showing one thing the file can say.
EXAMPLE = [
    ["Nintendo Entertainment System", "Super Mario Bros.", "", "own", "finished", "", "1999-12-25", "shelf"],
    [
        "Super Nintendo Entertainment System",
        "Legend of Zelda, The - A Link to the Past",
        "",
        "own",
        "playing",
        "",
        "",
        "",
    ],
    ["Mega Drive / Genesis", "Sonic the Hedgehog", "", "own", "", "", "", "file"],
    ["PlayStation", "Final Fantasy VII", "", "want", "", "", "", ""],
    ["Game Boy", "Tetris", "", "", "finished", "", "", ""],
]
