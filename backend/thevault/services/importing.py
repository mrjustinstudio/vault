"""Bringing a person's games over from another app. The rules: show what each
row matched before anything is added, add only what the person confirms and only
to their own list, make a backup first, and never make doubles.

Three ways in, all ending in the same preview:
1. A CSV file: The Vault's own (the one "Export my list" writes), or one
   made by another app with at least a name and a platform column, such as
   Playnite's.
2. LaunchBox's own files: a platform file from LaunchBox\\Data\\Platforms,
   or a zip of that folder (read_any finds out which it was given).
3. RomM, through its API: the address and a read-only client token the
   person makes in RomM, used for that one reading and never kept. Each row is matched to one game here: by
platform, then by name the way IGDB names are matched. Rows that fit more
than one game are left for the person to choose; nothing is saved until
they confirm, and then only on their own profile.

Nothing here talks to another server, and nothing starts by itself: a game
marked "want" by an import isn't sent to Requestarr.
"""

from __future__ import annotations

import csv
import io
import json
import operator
import re
import time
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import accumulate, count
from xml.parsers import expat

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import __version__
from ..models import (
    FORM_FILE,
    FORM_SHELF,
    FORMS,
    MARK_OWN,
    MARK_WANT,
    PLAY_STATUSES,
    RATING_MAX,
    Console,
    Game,
    IgdbMatch,
    Mark,
    Play,
    User,
)
from ..sources import http as net
from ..text import name_key
from ..words import keep
from . import marking
from .igdb import game_titles, loose_key, match_key

# A CSV this big is about 100,000 games; bigger is not a game list.
MAX_BYTES = 8 * 1024 * 1024
# LaunchBox's files say much more about each game (about 3 kB): a file or a
# zip may be this big, and the zip may unpack to UNZIPPED at most.
UPLOAD_MAX_BYTES = 48 * 1024 * 1024
# About 50,000 games (MAX_ROWS) of LaunchBox's XML, with room to spare.
UNZIPPED_MAX_BYTES = 192 * 1024 * 1024
MAX_FILES = 500
MAX_ROWS = 50_000
# How many games a row that fits several offers to choose from.
MAX_OPTIONS = 8
# Ids per IN (...) query: SQLite takes at most 32,766 values in one.
CHUNK = 5000
# The earliest start or finish day, the same as the play buttons allow (api/marks.py).
FIRST_DAY = date(1950, 1, 1)

# The Vault's own columns, in the order "Export my list" writes them.
COLUMNS = (
    "platform",
    "name",
    "variant",
    "mark",
    "play_status",
    "started_on",
    "finished_on",
    "form",
    "rating",
)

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
    # The person's own rating (Playnite's UserScore is 0 to 100 too).
    "rating": (
        "rating",
        "my rating",
        "user rating",
        "user score",
        "userscore",
        "personal rating",
        "your rating",
    ),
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
    "played": ("played",),
}
# Words that say a game was started, but none of ours means that: Playnite's
# "On Hold", RomM's "incomplete". Backlog would say the game is still to be
# played, so the game comes with no play status.
_NO_STATUS = frozenset({"on hold", "incomplete"})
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
    "atari bandai bally coleco commodore fairchild gce magnavox mattel microsoft nec nintendo "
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
# A (USA), [!] or (Rev 1) at the end of a file-style name. No brackets
# inside, so a name of many brackets takes no longer than a plain one.
_TAGS = re.compile(r"[\(\[][^\(\)\[\]]*[\)\]]\s*$")
# No game's name is longer; a longer one matches nothing.
MAX_NAME = 500
# Characters a spreadsheet treats as the start of a formula.
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


class ListError(ValueError):
    """The file can't be read as a game list. Its text is a sentence for the person (words.tr)."""


class TooBig(ListError):
    """The file is bigger than a game list of its kind."""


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
    # The person's own rating, 0 to 100.
    rating: int | None = None
    # Another name for the platform to try (RomM's slug), and the game's
    # IGDB id when the other app knows it (RomM), tried before the name.
    also: str = ""
    igdb_id: int | None = None
    # matched | choose | not_found | skipped
    state: str = "not_found"
    reason: str | None = None
    game_ids: list[int] = field(default_factory=list)


def _decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise TooBig(keep("That file is too big to be a game list."))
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


# Scales a rating can be written in as "4/5" or "8/10"; a plain number is out of 100.
_SCALES = (5, 10, 100)


def _rating(value: str) -> int | None:
    """A rating as 0 to 100: "85", "85%", "4/5" or "8.5/10". None for
    anything else, which says nothing (the game still comes)."""
    value = value.strip().rstrip("%").strip()
    if not value:
        return None
    top = 100
    if "/" in value:
        value, _, below = value.partition("/")
        try:
            top = int(below.strip())
        except ValueError:
            return None
        if top not in _SCALES:
            return None
    try:
        number = float(value.strip())
    except ValueError:
        return None
    if not 0 <= number <= top:
        return None
    return round(number * 100 / top)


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
            row.rating = _rating(cell("rating"))
            if row.rating is not None or row.play:
                row.started_on = _day(cell("started_on"))
                row.finished_on = _day(cell("finished_on"))
            rows.append(_finish(row))
    except csv.Error:
        raise ListError(
            keep("That file isn't a CSV file The Vault can read. Save it as CSV (UTF-8) and try again.")
        ) from None
    return rows


def _finish(row: Row) -> Row:
    """What every way in does last: a rated game was played, and a row with
    nothing to add is skipped."""
    if row.rating is not None and row.play is None:
        row.play = "played"
        if row.reason == "no_status":
            row.said = row.reason = None
    if not row.name or not row.platform:
        row.state, row.reason = "skipped", "empty"
    elif row.mark is None and row.play is None:
        reason = row.reason if row.reason not in (None, "no_status") else "nothing"
        row.state, row.reason = "skipped", reason
    return row


def read_any(data: bytes) -> list[Row]:
    """A CSV file, a LaunchBox platform file, or a zip of LaunchBox's files."""
    if data[:4] == b"PK\x03\x04":
        return read_launchbox_zip(data)
    if data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] == b"<":
        return read_launchbox([data])
    if len(data) > MAX_BYTES:
        raise TooBig(keep("That file is too big to be a game list."))
    return read_rows(data)


# A file that defines its own entities could make the reader unpack far more
# than it was given; LaunchBox's files never do.
_DOCTYPE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_NOT_LAUNCHBOX = keep(
    "That file isn't one The Vault can read. Give a CSV file, a platform file from LaunchBox's Data\\Platforms folder, or a zip of that folder."
)


# A zip's list of files is read whole when it's opened; a zip of
# LaunchBox's Platforms folder lists a few hundred.
MAX_ZIP_ENTRIES = 5000
MAX_ZIP_LIST = 1024 * 1024


def _zip_too_long(data: bytes) -> bool:
    """Whether the zip's list of files is longer than any LaunchBox zip's,
    from its last record, before it is read (Python reads it whole)."""
    end = data.rfind(b"PK\x05\x06", max(0, len(data) - 65_557))
    if end < 0 or end + 22 > len(data):
        return False  # not a zip: zipfile says so
    entries = int.from_bytes(data[end + 10 : end + 12], "little")
    listed = int.from_bytes(data[end + 12 : end + 16], "little")
    return entries > MAX_ZIP_ENTRIES or listed > MAX_ZIP_LIST


def read_launchbox_zip(data: bytes) -> list[Row]:
    if _zip_too_long(data):
        raise ListError(keep("That zip has too many files. Zip only LaunchBox's Data\\Platforms folder."))
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ListError(_NOT_LAUNCHBOX) from None
    reader = _LaunchBox()
    files = total = 0
    with zf:
        for info in zf.infolist():
            if info.is_dir() or not info.filename.lower().endswith(".xml"):
                continue
            files += 1
            if files > MAX_FILES:
                raise ListError(
                    keep("That zip has too many files. Zip only LaunchBox's Data\\Platforms folder.")
                )
            if info.flag_bits & 0x1:
                raise ListError(keep("That zip has a password. Zip the folder again without one."))
            total += info.file_size
            if total > UNZIPPED_MAX_BYTES:
                raise TooBig(keep("That zip is too big. Zip only LaunchBox's Data\\Platforms folder."))
            try:
                with zf.open(info) as f:
                    # Each file is read a piece at a time and never kept whole.
                    # The size the zip claims may be a lie: read no more than it.
                    reader.read(iter(lambda f=f: f.read(READ_CHUNK), b""), limit=info.file_size)
            except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
                raise ListError(_NOT_LAUNCHBOX) from None
    if not files:
        raise ListError(_NOT_LAUNCHBOX)
    return reader.done()


def read_launchbox(files: list[bytes]) -> list[Row]:
    """The games in LaunchBox platform files (Data\\Platforms\\*.xml). Each
    game LaunchBox lists is one the person has, as a file. Completed says
    finished; a game played (PlayCount) or rated says played. Other files
    in the folder (playlists, settings) have no games and add nothing."""
    reader = _LaunchBox()
    for body in files:
        reader.read((body[at : at + READ_CHUNK] for at in range(0, len(body), READ_CHUNK)), limit=len(body))
    return reader.done()


def _stars(value: str) -> int | None:
    """LaunchBox's 0 to 5 stars (halves too) as 0 to 100; 0 is no rating."""
    try:
        stars = float(value)
    except ValueError:
        return None
    if not 0 < stars <= 5:
        return None
    return round(stars * 20)


def _count(value: str) -> int:
    """A count LaunchBox wrote (PlayCount): 0 for anything that isn't plain
    digits of a sensible length ("²" passes isdigit but isn't a number)."""
    value = value.strip()
    if not value or len(value) > 9 or not value.isascii() or not value.isdigit():
        return 0
    return int(value)


# Pieces a file is read in.
READ_CHUNK = 64 * 1024
# Elements and depth one import may have. A big LaunchBox has about 100
# elements a game, and its games sit two deep; anything near these is not
# LaunchBox.
MAX_ELEMENTS = 8_000_000
MAX_DEPTH = 32
# The most text kept for one field of a game.
FIELD_MAX = 4096
# The parser keeps every different tag and attribute name until it's done,
# so a file of made-up names is refused early. LaunchBox's own files have
# about 200 names in all (most of them a game's fields) and no attributes.
MAX_NAMES = 2000
MAX_GAME_FIELDS = 500
MAX_ATTRIBUTES = 16
MAX_ATTRIBUTE_NAMES = 2000
# One tag, comment or other piece longer than this is refused: the parser
# holds it whole until it ends (text in a field is handed over as it comes).
MAX_PIECE = 1024 * 1024


class _Refused(Exception):
    """The file declares a DOCTYPE or an entity: LaunchBox's files never do."""


class _LaunchBox:
    """Reads LaunchBox's XML with expat, a piece at a time. Only the game
    being read is in memory, besides the rows made so far: every other
    element is dropped as soon as it is seen. Refuses any DOCTYPE or entity
    through the parser's own handlers (so no encoding can hide one), as
    well as by a byte search, and stops past MAX_ELEMENTS or MAX_DEPTH.

    What the parser keeps until it's done is held down too: different tag
    and attribute names (MAX_NAMES, MAX_ATTRIBUTE_NAMES), attributes on a
    tag, fields in a game, and any one piece the parser has to hold whole
    (MAX_PIECE, counted as bytes fed since a handler last ran)."""

    def __init__(self) -> None:
        self.rows: list[Row] = []
        self.found_any = False
        self.elements = 0

    def read(self, chunks, limit: int) -> None:
        p = expat.ParserCreate()
        p.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
        p.StartDoctypeDeclHandler = self._refuse
        p.EntityDeclHandler = self._refuse
        p.UnparsedEntityDeclHandler = self._refuse
        p.ExternalEntityRefHandler = self._refuse
        p.StartElementHandler = self._start
        p.EndElementHandler = self._end
        p.CharacterDataHandler = self._text
        # Comments, processing instructions and the XML declaration only
        # say the parser got through one, so a long one is caught below.
        p.CommentHandler = self._seen
        p.ProcessingInstructionHandler = self._seen
        p.XmlDeclHandler = self._seen
        p.StartCdataSectionHandler = self._seen
        p.EndCdataSectionHandler = self._seen
        p.buffer_text = True
        # Counted for each file: its parser lets go of them when it's done.
        self.names: set[str] = set()
        self.attribute_names: set[str] = set()
        self.depth = 0
        self.game: dict[str, str] | None = None
        self.field: str | None = None
        self.parts: list[str] = []
        self.size = 0
        self.unseen = 0
        size, tail, first = 0, b"", True
        try:
            for chunk in chunks:
                size += len(chunk)
                if size > limit:
                    raise ListError(_NOT_LAUNCHBOX)
                if first:
                    # UTF-16 or UTF-32 would hide a DOCTYPE from the byte
                    # search; LaunchBox writes UTF-8.
                    if chunk[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in chunk[:512]:
                        raise ListError(_NOT_LAUNCHBOX)
                    first = False
                if _DOCTYPE.search(tail + chunk):
                    raise ListError(_NOT_LAUNCHBOX)
                tail = chunk[-16:]
                for at in range(0, len(chunk), READ_CHUNK):
                    piece = chunk[at : at + READ_CHUNK]
                    self.unseen += len(piece)
                    p.Parse(piece, False)
                    if self.unseen > MAX_PIECE:
                        raise ListError(_NOT_LAUNCHBOX)
            p.Parse(b"", True)
        except (expat.ExpatError, _Refused):
            raise ListError(_NOT_LAUNCHBOX) from None

    def done(self) -> list[Row]:
        if not self.found_any:
            raise ListError(
                keep("No games in that file. Give the files in LaunchBox's Data\\Platforms folder.")
            )
        return self.rows

    def _refuse(self, *_args) -> None:
        raise _Refused

    def _seen(self, *_args) -> None:
        self.unseen = 0

    def _start(self, name: str, attrs) -> None:
        self.unseen = 0
        self.depth += 1
        self.elements += 1
        if self.elements > MAX_ELEMENTS or self.depth > MAX_DEPTH:
            raise ListError(keep("That file has too many rows. Split it into smaller files."))
        if name not in self.names:
            self.names.add(name)
            if len(self.names) > MAX_NAMES:
                raise ListError(_NOT_LAUNCHBOX)
        if attrs:
            if len(attrs) > MAX_ATTRIBUTES:
                raise ListError(_NOT_LAUNCHBOX)
            self.attribute_names.update(attrs)
            if len(self.attribute_names) > MAX_ATTRIBUTE_NAMES:
                raise ListError(_NOT_LAUNCHBOX)
        if self.depth == 2 and name == "Game":
            self.game = {}
            self.fields = 0
        elif self.depth == 3 and self.game is not None:
            self.fields += 1
            if self.fields > MAX_GAME_FIELDS:
                raise ListError(_NOT_LAUNCHBOX)
            self.field, self.parts, self.size = name, [], 0

    def _text(self, data: str) -> None:
        self.unseen = 0
        if self.field is not None and self.size < FIELD_MAX:
            self.parts.append(data[: FIELD_MAX - self.size])
            self.size += len(data)

    def _end(self, name: str) -> None:
        self.unseen = 0
        if self.depth == 3 and self.field is not None:
            if self.game is not None:
                self.game[self.field] = "".join(self.parts).strip()
            self.field, self.parts = None, []
        elif self.depth == 2 and self.game is not None:
            self._add(self.game)
            self.game = None
        self.depth -= 1

    def _add(self, f: dict[str, str]) -> None:
        self.found_any = True
        if len(self.rows) >= MAX_ROWS:
            raise ListError(keep("That file has too many rows. Split it into smaller files."))
        row = Row(
            line=len(self.rows) + 1,
            platform=_plain_cell(f.get("Platform")),
            name=_plain_cell(f.get("Title")),
            mark=MARK_OWN,
            form=FORM_FILE if f.get("ApplicationPath") else None,
        )
        if f.get("Completed", "").lower() == "true":
            row.play = "finished"
        row.rating = _stars(f.get("StarRatingFloat", "")) or _stars(f.get("StarRating", ""))
        if row.play is None and _count(f.get("PlayCount", "")) > 0:
            row.play = "played"
        self.rows.append(_finish(row))


# RomM: what rom_user.status says, as ours ("incomplete" says nothing we have).
_ROMM_STATUS = {
    "finished": "finished",
    "completed_100": "finished",
    "retired": "dropped",
    "never_playing": "dropped",
}
ROMM_PAGE = 1000
ROMM_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
# The whole reading, however slowly an address answers.
ROMM_DEADLINE = 300.0
# One page of 1,000 games is about 3 MB; more than this is not RomM.
ROMM_MAX_PAGE_BYTES = 8 * 1024 * 1024
# RomM's answers nest a few levels deep. Far deeper isn't RomM, and it's
# turned down before it's read: Python 3.14 and later read JSON nested
# millions deep, which takes a lot of memory for a moment.
ROMM_MAX_DEPTH = 64
# A JSON string, or one left open at the end; always matches from its
# quote on, so the whole body is gone through once.
_JSON_STRING = re.compile(rb'"(?:[^"\\]|\\.)*+"?', re.S)
_NOT_BRACKETS = bytes(c for c in range(256) if c not in b"[]{}")
_BRACKET_STEP = bytes.maketrans(b"[{]}", b"\x02\x02\x00\x00")


def json_depth(body: bytes) -> int:
    """How deep a JSON body's brackets go, leaving out any inside strings,
    without reading it."""
    brackets = _JSON_STRING.sub(b"", body).translate(None, _NOT_BRACKETS)
    if not brackets:
        return 0
    # An opener counts 2 and a closer 0, so the running total less the
    # number of brackets so far is the depth at each one.
    return max(map(operator.sub, accumulate(brackets.translate(_BRACKET_STEP)), count(1)))


_TOO_SLOW = keep("RomM took too long to answer. Try again, or check the address.")


class RommError(ListError):
    """RomM couldn't be read: the sentence says why (words.tr)."""


def _romm_page(http: httpx.Client, offset: int, deadline: float) -> dict:
    params = {
        "limit": ROMM_PAGE,
        "offset": offset,
        "order_by": "id",
        "with_char_index": "false",
        "with_rom_id_index": "false",
        "with_provider_metadata": "false",
    }
    try:
        with http.stream("GET", "/api/roms", params=params) as r:
            if r.status_code in (401, 403):
                raise RommError(
                    keep(
                        "RomM didn't accept that token. Make a new one with the roms.read and roms.user.read scopes."
                    )
                )
            if r.status_code != 200:
                raise RommError(keep("That address answered, but not like RomM. Check it and try again."))
            parts, size = [], 0
            for chunk in r.iter_bytes():
                parts.append(chunk)
                size += len(chunk)
                if time.monotonic() > deadline:
                    raise RommError(_TOO_SLOW)
                if size > ROMM_MAX_PAGE_BYTES:
                    raise RommError(keep("That address answered, but not like RomM. Check it and try again."))
    except httpx.HTTPError:
        raise RommError(
            keep("Couldn't reach RomM at that address. Check it, and that this server can reach it.")
        ) from None
    body = b"".join(parts)
    if json_depth(body) > ROMM_MAX_DEPTH:
        raise RommError(keep("That address answered, but not like RomM. Check it and try again."))
    try:
        page = json.loads(body)
    except (ValueError, RecursionError):
        # RecursionError: JSON nested far deeper than RomM's answers ever are.
        page = None
    # Every item is a game, an object: anything else isn't RomM's answer.
    # (Python 3.15 reads JSON nested far deeper than 3.13 did, so it's the
    # shape that's checked, not only that it could be read.)
    if (
        not isinstance(page, dict)
        or not isinstance(page.get("items"), list)
        or not all(isinstance(rom, dict) for rom in page["items"])
    ):
        raise RommError(keep("That address answered, but not like RomM. Check it and try again."))
    return page


def read_romm(address: str, token: str) -> list[Row]:
    """Every game in the person's RomM, with their own status and rating
    (rom_user). Only GETs; the token goes to that address only, isn't
    followed to another one (no redirects) and isn't kept."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": f"TheVault/{__version__} (reads a RomM library once, for an import)",
    }
    rows: list[Row] = []
    with httpx.Client(
        base_url=address.rstrip("/"),
        headers=headers,
        timeout=ROMM_TIMEOUT,
        follow_redirects=False,
        transport=net.TRANSPORT,
    ) as http:
        offset = 0
        deadline = time.monotonic() + ROMM_DEADLINE
        while True:
            if time.monotonic() > deadline:
                raise RommError(_TOO_SLOW)
            page = _romm_page(http, offset, deadline)
            items = page["items"]
            for rom in items:
                if not isinstance(rom, dict):
                    continue
                if len(rows) >= MAX_ROWS:
                    raise RommError(keep("That RomM has more games than one import takes."))
                rows.append(_romm_row(len(rows) + 1, rom))
            offset += len(items)
            total = page.get("total")
            if not items or (isinstance(total, int) and offset >= total) or len(items) < ROMM_PAGE:
                break
    return rows


def _text(value) -> str:
    return _plain_cell(value) if isinstance(value, str) else ""


def _romm_row(line: int, rom: dict) -> Row:
    igdb = rom.get("igdb_id")
    row = Row(
        line=line,
        platform=_text(rom.get("platform_display_name")) or _text(rom.get("platform_slug")),
        also=_text(rom.get("platform_slug")),
        name=_text(rom.get("name")) or _text(rom.get("fs_name_no_tags")) or _text(rom.get("fs_name")),
        igdb_id=igdb if isinstance(igdb, int) and not isinstance(igdb, bool) and igdb > 0 else None,
        mark=MARK_OWN,
        form=FORM_FILE,
    )
    mine = rom.get("rom_user") if isinstance(rom.get("rom_user"), dict) else {}
    status = mine.get("status")
    if not isinstance(status, str):
        status = None
    if status in _ROMM_STATUS:
        row.play = _ROMM_STATUS[status]
    elif status == "incomplete":
        row.said, row.reason = "incomplete", "no_status"
    elif mine.get("now_playing") is True:
        row.play = "playing"
    elif mine.get("backlogged") is True:
        row.play = "backlog"
    rating = mine.get("rating")
    if isinstance(rating, int) and not isinstance(rating, bool) and 1 <= rating <= 10:
        row.rating = rating * 10
    return _finish(row)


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
        if len(name) > MAX_NAME:
            return set()
        tries = [name]
        bare = name
        while _TAGS.search(bare):
            bare = _TAGS.sub("", bare).rstrip()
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
        if console_id is None and row.also:
            console_id = platforms.find(row.also)
        if console_id is None:
            row.state, row.reason = "not_found", "platform"
            continue
        wanted[console_id].append(row)
    for console_id, these in wanted.items():
        names = Names(
            list(db.scalars(select(Game).where(Game.console_id == console_id, Game.listed.is_(True))))
        )
        by_igdb: dict[int, set[int]] = defaultdict(set)
        if any(r.igdb_id for r in these):
            for game_id, igdb_id in db.execute(
                select(IgdbMatch.game_id, IgdbMatch.igdb_id)
                .join(Game, Game.id == IgdbMatch.game_id)
                .where(IgdbMatch.console_id == console_id, Game.listed.is_(True))
            ):
                by_igdb[igdb_id].add(game_id)
        for row in these:
            ids = by_igdb.get(row.igdb_id, set()) if row.igdb_id else set()
            ids = ids or names.find(row.name)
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
    rating: int | None = None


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
                    marking.touched(row)
                    outcomes.add("saved")
                elif form and row.form != form:
                    outcomes.add("kept")
                else:
                    outcomes.add("same")
            elif row.status == MARK_WANT and item.mark == MARK_OWN:
                # As the I own this button does: take back a request still
                # waiting in Requestarr, and forget it here.
                marking.cancel_later(db, row)
                row.request_id = row.request_status = row.request_note = None
                row.status = MARK_OWN
                row.form = form
                marking.touched(row)
                outcomes.add("saved")
            else:
                outcomes.add("kept")
        rating = item.rating if item.rating is not None and 0 <= item.rating <= RATING_MAX else None
        # A rated game was played.
        play = item.play or ("played" if rating is not None else None)
        if play in PLAY_STATUSES:
            row = plays.get(item.game_id)
            if row is None:
                started, finished = day(item.started_on), day(item.finished_on)
                if started and finished and finished < started:
                    started = finished = None
                db.add(
                    Play(
                        user_id=user.id,
                        game_id=item.game_id,
                        status=play,
                        started_on=started,
                        finished_on=finished,
                        rating=rating,
                    )
                )
                outcomes.add("saved")
            else:
                outcomes.add("same" if row.status == play else "kept")
                # The rating is its own answer: the file's fills one the
                # person hadn't given, and never changes theirs.
                if rating is not None and row.rating is None:
                    row.rating = rating
                    outcomes.add("saved")
                elif rating is not None and row.rating != rating:
                    outcomes.add("kept")
        for result in ("saved", "kept", "same"):
            if result in outcomes:
                counts[result] += 1
                break
    db.flush()
    marking.forget_removals(db, user)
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
                str(p.rating) if p and p.rating is not None else "",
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
    [
        "Nintendo Entertainment System",
        "Super Mario Bros.",
        "",
        "own",
        "finished",
        "",
        "1999-12-25",
        "shelf",
        "90",
    ],
    [
        "Super Nintendo Entertainment System",
        "Legend of Zelda, The - A Link to the Past",
        "",
        "own",
        "playing",
        "",
        "",
        "",
        "",
    ],
    ["Mega Drive / Genesis", "Sonic the Hedgehog", "", "own", "", "", "", "file", ""],
    ["PlayStation", "Final Fantasy VII", "", "want", "", "", "", "", ""],
    ["Game Boy", "Tetris", "", "", "finished", "", "", "", "4/5"],
]
