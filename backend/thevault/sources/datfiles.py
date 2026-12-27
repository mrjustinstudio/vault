"""No-Intro and Redump list files (Logiqx XML, .dat or .xml): find them,
read their headers, read their entries, and make sense of entry names.

Files are only ever read. The name rules follow the naming both groups use:
"Title (Region, Region) (En,Fr) (Rev 1) (Beta)", with "[BIOS]" in front of
system files and "[b]" on bad dumps.
"""

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

SUFFIXES = {".dat", ".xml"}

# Region names used in list entry names; a group made only of these is the region list.
REGIONS: tuple[str, ...] = (
    "USA", "Europe", "Japan", "World", "Asia", "Australia", "Brazil", "Canada", "China",
    "France", "Germany", "Hong Kong", "Italy", "Korea", "Netherlands", "Spain", "Sweden",
    "Taiwan", "UK", "Russia", "Scandinavia", "Latin America", "Mexico", "Poland", "Portugal",
    "Greece", "Denmark", "Finland", "Norway", "India", "Argentina", "Austria", "Belgium",
    "Switzerland", "Croatia", "Ireland", "New Zealand", "South Africa", "Turkey", "Israel",
    "United Arab Emirates", "Unknown",
)  # fmt: skip
_REGION_OF = {r.lower(): r for r in REGIONS}

# Which of The Vault's three regions each list region belongs to. "World" is all three.
BUCKETS = {
    "na": {"USA", "Canada"},
    "eu": {
        "Europe", "UK", "France", "Germany", "Spain", "Italy", "Netherlands", "Sweden",
        "Scandinavia", "Denmark", "Finland", "Norway", "Poland", "Portugal", "Greece",
        "Austria", "Belgium", "Switzerland", "Croatia", "Ireland", "Russia",
    },
    "jp": {"Japan"},
}  # fmt: skip

# Releases that aren't a plain licensed game, by what their name says.
_NOT_A_GAME: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("beta", re.compile(r"^(beta|proto|prototype|possible proto|preproduction|alpha|debug)(\s.*)?$", re.I)),
    ("demo", re.compile(r"^(demo|sample|kiosk|kiosk demo|promo|trial edition)(\s.*)?$", re.I)),
    ("unlicensed", re.compile(r"^unl$", re.I)),
    ("pirate", re.compile(r"^pirate$", re.I)),
    ("aftermarket", re.compile(r"^(aftermarket|homebrew)$", re.I)),
    ("program", re.compile(r"^(program|test program|sdk build|enhancement chip)$", re.I)),
)
# Redump <category> values that aren't games.
_OTHER_CATEGORIES = {
    "applications", "educational", "multimedia", "video", "coverdiscs", "bonus discs",
    "add-ons", "audio", "demos", "preproduction",
}  # fmt: skip
_GROUP = re.compile(r"\(([^()]*)\)")
_LANGUAGE = re.compile(r"^[A-Z][a-z](?:-[A-Z][a-z]+)?$")
_REVISION = re.compile(r"^(rev\s+[\w.]+|v\d[\w.]*)$", re.I)
_ARTICLE = re.compile(r"^(?P<head>.+?), (?P<art>The|A|An)(?P<rest>(?: - .*)?)$")
_LEADING_ARTICLE = re.compile(r"^(the|a|an)\s+", re.I)


@dataclass(frozen=True)
class ListFile:
    path: Path
    name: str
    version: str
    source: str  # "No-Intro", "Redump" or "Other"


@dataclass(frozen=True)
class Entry:
    name: str
    id: str | None
    clone_of_id: str | None
    clone_of: str | None
    category: str | None
    size: int | None
    crc32: str | None
    sha1: str | None
    serial: str | None


@dataclass(frozen=True)
class NameInfo:
    base: str
    regions: tuple[str, ...]
    languages: tuple[str, ...]
    revision: str | None
    not_a_game: frozenset[str]


def _source(header: ET.Element) -> str:
    text = " ".join((header.findtext(t) or "") for t in ("homepage", "url", "author", "description", "name"))
    text = text.lower()
    if "redump" in text:
        return "Redump"
    if "no-intro" in text or "nointro" in text:
        return "No-Intro"
    return "Other"


def read_header(path: Path) -> ListFile | None:
    """The list's name, version and maker, or None when it isn't a list."""
    try:
        with path.open("rb") as f:
            for _event, el in ET.iterparse(f, events=("end",)):
                if el.tag == "header":
                    name = " ".join((el.findtext("name") or "").split())
                    if not name:
                        return None
                    return ListFile(path, name, (el.findtext("version") or "").strip(), _source(el))
                if el.tag in ("game", "machine"):
                    return None
    except (ET.ParseError, OSError) as e:
        log.warning("Skipping %s: %s", path.name, e)
    return None


def find_lists(folder: Path) -> dict[str, ListFile]:
    """Every list in the folder (and below), by header name. When a name
    shows up more than once, the newest version wins."""
    out: dict[str, ListFile] = {}
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() not in SUFFIXES or not path.is_file():
            continue
        lf = read_header(path)
        if lf is None:
            continue
        old = out.get(lf.name)
        if old is None or lf.version >= old.version:
            out[lf.name] = lf
    return out


def _int(text: str | None) -> int | None:
    try:
        return int(text) if text else None
    except ValueError:
        return None


def _attr(rom: ET.Element | None, key: str) -> str | None:
    value = (rom.get(key) or "").strip().lower() if rom is not None else ""
    return value or None


def _main_file(roms: list[ET.Element]) -> ET.Element | None:
    """The file a game is matched by: the first that isn't a cue sheet."""
    for rom in roms:
        if not (rom.get("name") or "").lower().endswith(".cue"):
            return rom
    return roms[0] if roms else None


def read_entries(path: Path) -> Iterator[Entry]:
    """Every entry in a list, one at a time, without holding the whole file."""
    with path.open("rb") as f:
        for _event, el in ET.iterparse(f, events=("end",)):
            if el.tag not in ("game", "machine"):
                continue
            roms = el.findall("rom")
            main = _main_file(roms)
            sizes = [_int(r.get("size")) for r in roms]
            serial = (main.get("serial") if main is not None else None) or el.findtext("serial")
            if serial and serial.strip().lower() in {"!n/a", "n/a", "unknown"}:
                serial = None
            yield Entry(
                name=(el.get("name") or "").strip(),
                id=el.get("id"),
                clone_of_id=el.get("cloneofid"),
                clone_of=el.get("cloneof"),
                category=el.findtext("category"),
                size=sum(s for s in sizes if s) or None,
                crc32=_attr(main, "crc"),
                sha1=_attr(main, "sha1"),
                serial=serial.strip()[:128] if serial else None,
            )
            el.clear()


def parse_name(name: str, category: str | None = None) -> NameInfo:
    """Base title, regions, languages, revision and anything that makes it
    not a plain game, from one entry name."""
    text = name.strip()
    flags: set[str] = set()
    if text.lower().startswith("[bios]"):
        flags.add("program")
        text = text[6:].strip()
    if "[b]" in text:
        flags.add("bad dump")
    regions: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    revision = None
    for group in _GROUP.findall(text):
        parts = [p.strip() for p in group.split(",")]
        if not regions and parts and all(p.lower() in _REGION_OF for p in parts):
            regions = tuple(_REGION_OF[p.lower()] for p in parts)
            continue
        if not languages and parts and all(_LANGUAGE.match(p) for p in parts):
            languages = tuple(parts)
            continue
        if revision is None and len(parts) == 1 and _REVISION.match(parts[0]):
            revision = parts[0]
            continue
        for p in parts:
            for flag, rx in _NOT_A_GAME:
                if rx.match(p):
                    flags.add(flag)
    if category and category.strip().lower() in _OTHER_CATEGORIES:
        flags.add("not a game")
    base = text.split(" (", 1)[0].split(" [", 1)[0].strip() or text
    return NameInfo(base, regions or ("Unknown",), languages, revision, frozenset(flags))


def display_title(base: str) -> str:
    """'Legend of Zelda, The - A Link to the Past' -> 'The Legend of Zelda - A Link to the Past'."""
    # Reviewed: searches cap the text at 100 characters and list names are short.
    # codeql[py/polynomial-redos]
    m = _ARTICLE.match(base)
    return f"{m['art']} {m['head']}{m['rest']}" if m else base


def sort_title(title: str) -> str:
    """What A to Z sorts on: lower case, no leading article, letters and digits."""
    text = _LEADING_ARTICLE.sub("", display_title(title).lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())[:255]


def buckets(regions: tuple[str, ...] | list[str]) -> set[str]:
    """Which of North America, Europe and Japan these list regions cover."""
    if "World" in regions:
        return {"na", "eu", "jp"}
    return {b for b, names in BUCKETS.items() if names & set(regions)}
