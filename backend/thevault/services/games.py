"""The games loader: every game on every console, from the No-Intro and
Redump lists in the lists folder (THEVAULT_LISTS_DIR). The files are only
read, never changed.

Each console's list entries are grouped into games: No-Intro's
parent/clone lists already group a game's regional releases and
revisions; Redump's lists and plain No-Intro lists are grouped by title.
Each entry is kept as a version (a game on two discs is one version).
Betas, demos, pirate copies, homebrew and system files are left out, and
so is a bad dump of a release that also has a good dump; unlicensed games
are kept but flagged.

A game keeps its id from one reading to the next, so marks people put on
it stay put. A game a newer list no longer has is hidden, not deleted.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..catalog.consoles import CONSOLES
from ..catalog.lists import LISTS
from ..config import settings
from ..db import SessionLocal
from ..models import Game, GameVersion, LoadRun, Setting, utcnow
from ..sources import datfiles
from ..text import slugify
from ..words import keep
from .reference import seed_consoles

log = logging.getLogger(__name__)

SOURCE = "games"
NO_FOLDER = keep(
    "Set THEVAULT_LISTS_DIR to the folder that holds the No-Intro and Redump lists, restart The "
    "Vault, and try again."
)
# The lists last read, so the weekly check can tell when they change.
SEEN_KEY = "games.lists_seen"
# Which version names a game, best first.
PREFERRED = ("USA", "World", "Europe", "UK", "Canada", "Australia", "Japan")
_DISC = re.compile(r"\s*\(Disc [^)]*\)", re.I)
_TAG = re.compile(r"\(([^()]*)\)")
# Kinds of entry that aren't a released game. Unlicensed games stay, flagged.
_LEFT_OUT = {"beta", "demo", "pirate", "aftermarket", "program", "bad dump", "not a game"}


def lists_dir() -> Path | None:
    folder = settings.lists_dir
    return folder if folder and folder.is_dir() else None


def fingerprint(folder: Path) -> str:
    """Changes whenever a list file is added, removed or replaced."""
    # Reviewed: a change detector, not security. Changing the hash would
    # change saved values and make every start reload the lists once.
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
    h = hashlib.sha1(usedforsecurity=False)
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() in datfiles.SUFFIXES and path.is_file():
            st = path.stat()
            h.update(f"{path.relative_to(folder).as_posix()}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


@dataclass
class Version:
    name: str
    title: str
    regions: tuple[str, ...]
    languages: tuple[str, ...]
    revision: str | None
    serial: str | None
    size: int | None
    crc32: str | None
    sha1: str | None
    list_name: str
    unlicensed: bool
    discs: int = 1

    def rank(self) -> tuple:
        spots = [PREFERRED.index(r) for r in self.regions if r in PREFERRED]
        bad = "[b]" in self.name
        return (
            min(spots, default=len(PREFERRED)),
            bad,
            self.unlicensed,
            self.revision is not None,
            self.name,
        )


@dataclass
class Group:
    key: str
    source: str
    versions: list[Version] = field(default_factory=list)

    def add(self, v: Version) -> None:
        """A further disc of a version already here adds to it."""
        for old in self.versions:
            if old.name == v.name and old.list_name == v.list_name:
                old.discs += 1
                old.size = (old.size or 0) + (v.size or 0) or None
                return
        self.versions.append(v)

    def ordered(self) -> list[Version]:
        return sorted(self.versions, key=Version.rank)


def group_entries(lf: datfiles.ListFile, entries: list[datfiles.Entry]) -> dict[str, Group]:
    """One list's entries as games, keyed so the same game gets the same key next time."""
    parent_clone = any(e.clone_of_id or e.clone_of for e in entries)
    groups: dict[str, Group] = {}
    # A bad dump stays out only beside a good dump of the same release. Some
    # releases are only known from a bad one: a few dozen DS games, and the
    # European name of others ("Beauty Salon", the US "Salon Superstar").
    bad_only: list[tuple[str, datfiles.Entry, datfiles.NameInfo]] = []
    for e in entries:
        info = datfiles.parse_name(e.name, e.category)
        left_out = info.not_a_game & _LEFT_OUT
        if left_out == {"bad dump"} and info.base:
            bad_only.append((_group_key(lf, e, info, parent_clone), e, info))
            continue
        if left_out or not info.base:
            continue
        _add(groups, lf, _group_key(lf, e, info, parent_clone), e, info)
    good = {key: {v.name for v in g.versions} for key, g in groups.items()}
    for key, e, info in bad_only:
        if _version_name(e.name).replace(" [b]", "") not in good.get(key, set()):
            _add(groups, lf, key, e, info)
    return groups


def _version_name(name: str) -> str:
    return " ".join(_DISC.sub("", name).split())


def _group_key(lf: datfiles.ListFile, e: datfiles.Entry, info: datfiles.NameInfo, parent_clone: bool) -> str:
    if parent_clone and e.id:
        return f"{lf.source}:{lf.name}:{e.clone_of_id or e.id}"
    if parent_clone:
        return f"{lf.source}:{lf.name}:{e.clone_of or _DISC.sub('', e.name)}"
    return f"{lf.source}:{lf.name}:{datfiles.sort_title(info.base)}"


def _add(
    groups: dict[str, Group], lf: datfiles.ListFile, key: str, e: datfiles.Entry, info: datfiles.NameInfo
) -> None:
    g = groups.setdefault(key, Group(key, lf.source))
    g.add(
        Version(
            name=_version_name(e.name),
            title=datfiles.display_title(info.base),
            regions=info.regions,
            languages=info.languages,
            revision=info.revision,
            serial=e.serial,
            size=e.size,
            crc32=e.crc32,
            sha1=e.sha1,
            list_name=lf.name,
            unlicensed="unlicensed" in info.not_a_game,
        )
    )


def _titles(group: Group) -> dict[str, str | None]:
    """The game's main title and what each region calls it."""
    ordered = group.ordered()
    out: dict[str, str | None] = {"title": ordered[0].title}
    for bucket in ("na", "eu", "jp"):
        out[f"title_{bucket}"] = next(
            (v.title for v in ordered if bucket in datfiles.buckets(v.regions)), None
        )
    return out


def _region_list(versions: list[Version]) -> list[str]:
    seen: list[str] = []
    for v in sorted(versions, key=Version.rank):
        for r in v.regions:
            if r not in seen:
                seen.append(r)
    return seen


def _tags(v: Version) -> list[str]:
    """The name's tags besides regions, languages and revision ("Capcom Town", "Unl")."""
    return [
        part
        for part in _TAG.findall(v.name)
        if part != ", ".join(v.regions) and part != ",".join(v.languages) and part != v.revision
    ]


def _tell_apart(v: Version) -> list[str]:
    """What sets this version apart when another game has its title: the
    name's other tags ("Atari Anthology", "Unl"), then its regions."""
    return _tags(v) + list(v.regions)


def _unique_slug(title: str, taken: set[str], hints: list[str]) -> str:
    """The title's slug; when it's taken, the title plus what tells it apart
    ("asteroids-atari-anthology", "casper-japan"); numbers only as a last resort."""
    base = slugify(title)
    candidates = [base]
    for n in range(1, len(hints) + 1):
        candidates.append(slugify(" ".join([title, *hints[:n]])))
    slug = next((c for c in candidates if c not in taken), None)
    n = 2
    while slug is None:
        slug = f"{base}-{n}" if f"{base}-{n}" not in taken else None
        n += 1
    taken.add(slug)
    return slug


def save_console_games(db: Session, console_id: int, groups: dict[str, Group]) -> dict[str, int]:
    """Bring one console's games in line with its lists. Returns counts."""
    existing = list(db.scalars(select(Game).where(Game.console_id == console_id)))
    by_key = {g.list_key: g for g in existing}
    by_id = {g.id: g for g in existing}
    by_name: dict[str, int] = {}
    by_sha1: dict[str, int] = {}
    if existing:
        rows = db.execute(
            select(GameVersion.game_id, GameVersion.name, GameVersion.sha1)
            .join(Game, Game.id == GameVersion.game_id)
            .where(Game.console_id == console_id)
        )
        for game_id, name, sha1 in rows:
            by_name.setdefault(name, game_id)
            if sha1:
                by_sha1.setdefault(sha1, game_id)

    # Same key first; then a game whose versions match, for a game whose parent changed.
    chosen: dict[str, Game] = {}
    claimed: set[int] = set()
    for key in groups:
        if key in by_key:
            chosen[key] = by_key[key]
            claimed.add(by_key[key].id)
    for key, group in groups.items():
        if key in chosen:
            continue
        for v in group.versions:
            game_id = by_name.get(v.name) or (by_sha1.get(v.sha1) if v.sha1 else None)
            if game_id and game_id not in claimed:
                chosen[key] = by_id[game_id]
                claimed.add(game_id)
                break

    taken = {g.slug for g in existing}
    # The best-known release of a title gets the plain address.
    in_order = sorted(groups.items(), key=lambda kv: (kv[1].ordered()[0].rank(), kv[0]))
    for key, group in in_order:
        game = chosen.get(key)
        titles = _titles(group)
        if game is None:
            hints = _tell_apart(group.ordered()[0])
            game = Game(console_id=console_id, slug=_unique_slug(titles["title"] or "game", taken, hints))
            db.add(game)
            chosen[key] = game
        regions = _region_list(group.versions)
        reach = datfiles.buckets(regions)
        game.list_key = key
        game.title = (titles["title"] or game.slug)[:255]
        game.title_na, game.title_eu, game.title_jp = (
            titles["title_na"],
            titles["title_eu"],
            titles["title_jp"],
        )
        game.sort_title = datfiles.sort_title(game.title) or game.slug
        game.regions = ",".join(regions)[:500]
        game.in_na, game.in_eu, game.in_jp = "na" in reach, "eu" in reach, "jp" in reach
        game.unlicensed = all(v.unlicensed for v in group.versions)
        game.source = group.source
        game.listed = True
    # Games sharing a title on this console get a short note that tells them
    # apart in lists ("Capcom Town"); the best-known one needs none.
    by_title: dict[str, list[str]] = {}
    for key, _group in in_order:
        by_title.setdefault(chosen[key].title.lower(), []).append(key)
    for keys in by_title.values():
        for n, key in enumerate(keys):
            best = groups[key].ordered()[0]
            note = ", ".join(_tags(best)) or (", ".join(best.regions) if n else "")
            chosen[key].variant = note[:120] if len(keys) > 1 and note else None
    kept = {c.id for c in chosen.values() if c.id}
    gone = [g for g in existing if g.id not in kept]
    for g in gone:
        g.listed = False
    db.flush()

    db.execute(
        delete(GameVersion).where(
            GameVersion.game_id.in_(select(Game.id).where(Game.console_id == console_id))
        )
    )
    rows = [
        {
            "game_id": chosen[key].id,
            "name": v.name[:500],
            "title": v.title[:255],
            "regions": ",".join(v.regions)[:500],
            "languages": ",".join(v.languages)[:128] or None,
            "revision": v.revision,
            "serial": v.serial,
            "size": v.size,
            "discs": v.discs,
            "unlicensed": v.unlicensed,
            "crc32": v.crc32,
            "sha1": v.sha1,
            "list_name": v.list_name[:255],
        }
        for key, group in groups.items()
        for v in group.ordered()
    ]
    if rows:
        db.execute(insert(GameVersion), rows)
    return {"games": len(groups), "versions": len(rows), "hidden": len(gone)}


def _seen(db: Session) -> str | None:
    row = db.get(Setting, SEEN_KEY)
    return row.value if row else None


def due() -> bool:
    """True when the lists folder is set and its lists changed since the last reading."""
    folder = lists_dir()
    if folder is None:
        return False
    with SessionLocal() as db:
        return _seen(db) != fingerprint(folder)


def run(
    run_id: int | None = None,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
) -> int:
    """Read every console's lists. Returns the LoadRun id; its ``ok`` says how it went."""
    with session_factory() as db:
        row = db.get(LoadRun, run_id) if run_id else None
        if row is None:
            row = LoadRun(source=SOURCE)
            db.add(row)
            db.commit()
        problems: list[str] = []

        def stage(text: str) -> None:
            log.info("Game lists: %s", text)
            row.stage = text
            db.commit()

        try:
            folder = lists_dir()
            if folder is None:
                raise FileNotFoundError(NO_FOLDER)
            stage("Finding the lists")
            print_ = fingerprint(folder)
            seen = db.get(Setting, SEEN_KEY) or Setting(key=SEEN_KEY)
            seen.value = print_
            db.add(seen)
            found = datfiles.find_lists(folder)
            consoles = seed_consoles(db)
            db.commit()

            names = {d.slug: d.name for d in CONSOLES}
            todo = [(slug, lists) for slug, lists in LISTS.items() if slug in consoles]
            missing = [names[s] for s, lists in todo if not any(n in found for n in lists)]
            if missing:
                problems.append("No list in the folder for: " + ", ".join(missing))
            todo = [(s, lists) for s, lists in todo if names[s] not in missing]

            totals = {"games": 0, "versions": 0, "hidden": 0, "unlicensed": 0}
            for n, (slug, lists) in enumerate(todo, 1):
                stage(f"Reading {names[slug]}, {n} of {len(todo)}")
                groups: dict[str, Group] = {}
                for name in lists:
                    lf = found.get(name)
                    if lf is None:
                        continue
                    try:
                        entries = list(datfiles.read_entries(lf.path))
                    except Exception as e:  # one broken file shouldn't stop the rest
                        problems.append(f"Couldn't read {lf.path.name}: {type(e).__name__}")
                        continue
                    for key, g in group_entries(lf, entries).items():
                        if key in groups:
                            for v in g.versions:
                                groups[key].add(v)
                        else:
                            groups[key] = g
                counts = save_console_games(db, consoles[slug].id, groups)
                db.commit()
                for k in ("games", "versions", "hidden"):
                    totals[k] += counts[k]
                totals["unlicensed"] += sum(
                    1 for g in groups.values() if all(v.unlicensed for v in g.versions)
                )

            row.counts = json.dumps(
                {
                    "lists_found": len(found),
                    "consoles_with_games": len(todo),
                    "games": totals["games"],
                    "unlicensed": totals["unlicensed"],
                    "versions": totals["versions"],
                    "hidden": totals["hidden"],
                }
            )
            row.ok = True
            row.stage = "Done"
        except FileNotFoundError as e:
            db.rollback()
            row = db.get(LoadRun, row.id)
            row.ok, row.stage = False, "Stopped"
            row.error = str(e)[:1000] if str(e) == NO_FOLDER else "The lists folder went away during the run."
            log.warning("Game lists stopped: %s", row.error)
        except Exception as e:  # keep the run row honest, then let the log show the details
            db.rollback()
            row = db.get(LoadRun, row.id)
            row.ok, row.stage = False, "Stopped"
            row.error = f"Unexpected error: {type(e).__name__}"
            log.exception("Game lists failed")
        finally:
            row.problems = "\n".join(problems)[:20_000] or None
            row.finished_at = utcnow()
            db.commit()
            if row.ok:
                log.info("Game lists read: %s", row.counts)
        return row.id
