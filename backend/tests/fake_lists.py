"""Small made-up No-Intro and Redump lists for the game list tests. Names
follow the groups' naming; the games, ids and checksums are invented."""

from __future__ import annotations

import hashlib
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


def _header(name: str, version: str, homepage: str) -> str:
    return (
        '<?xml version="1.0"?>\n<datafile>\n\t<header>\n'
        f"\t\t<name>{escape(name)}</name>\n\t\t<description>{escape(name)}</description>\n"
        f"\t\t<version>{version}</version>\n\t\t<homepage>{homepage}</homepage>\n\t</header>\n"
    )


def nointro(folder: Path, name: str, version: str, games: list[tuple], file: str | None = None) -> Path:
    """games: (id, cloneofid or None, entry name, serial or None)."""
    out = [_header(name, version, "No-Intro")]
    for gid, parent, entry, serial in games:
        clone = f' cloneofid="{parent}"' if parent else ""
        extra = f" serial={quoteattr(serial)}" if serial else ""
        out.append(
            f'\t<game name={quoteattr(entry)} id="{gid}"{clone}>\n'
            f"\t\t<description>{escape(entry)}</description>\n"
            f'\t\t<rom name={quoteattr(entry + ".nes")} size="40976" crc="0A0B0C0D"'
            f' sha1="{sha1(entry).upper()}"{extra}/>\n\t</game>\n'
        )
    out.append("</datafile>\n")
    path = folder / (file or f"{name} ({version}).dat")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(out), encoding="utf-8")
    return path


def redump(folder: Path, name: str, version: str, games: list[tuple]) -> Path:
    """games: (entry name, category, serial or None)."""
    out = [_header(name, version, "redump.org")]
    for entry, category, serial in games:
        serial_tag = f"\t\t<serial>{escape(serial)}</serial>\n" if serial else ""
        out.append(
            f"\t<game name={quoteattr(entry)}>\n\t\t<category>{category}</category>\n"
            f"\t\t<description>{escape(entry)}</description>\n{serial_tag}"
            f'\t\t<rom name={quoteattr(entry + ".cue")} size="100" crc="11111111" sha1="{sha1(entry + "cue")}"/>\n'
            f'\t\t<rom name={quoteattr(entry + " (Track 1).bin")} size="700000000" crc="22222222"'
            f' sha1="{sha1(entry)}"/>\n\t</game>\n'
        )
    out.append("</datafile>\n")
    path = folder / f"{name} - Datfile ({len(games)}) ({version}).dat"
    path.write_text("".join(out), encoding="utf-8")
    return path


NES = "Nintendo - Nintendo Entertainment System (Headered)"
NES_GAMES = [
    ("0001", None, "Mega Man (USA)", None),
    ("0002", "0001", "Rockman (Japan)", None),
    ("0003", "0001", "Mega Man (Europe) (Rev 1)", None),
    ("0004", "0001", "Mega Man (USA) (Beta)", None),
    ("0010", None, "Legend of Zelda, The (USA)", None),
    ("0011", "0010", "Zelda no Densetsu - The Hyrule Fantasy (Japan) (En)", None),
    ("0020", None, "Tetris (USA) (Unl)", None),
    ("0030", None, "[BIOS] Family Computer Disk System (Japan)", None),
    ("0040", None, "Super Mario Bros. (World)", None),
    ("0041", "0040", "Super Mario Bros. (Europe) (Switch Online)", None),
    ("0050", None, "Action 52 (USA) (Pirate)", None),
    ("0060", None, "Star Keeper (World) (Aftermarket) (Unl)", None),
    ("0070", None, "1942 (Japan, USA) (En)", None),
    ("0080", None, "Duck Hunt (World) (Demo) (Kiosk)", None),
]

GB = "Nintendo - Game Boy"
GB_GAMES = [
    ("0001", None, "Tetris (World) (Rev 1)", "DMG-TRA"),
    ("0002", "0001", "Tetris (Japan) (En)", "DMG-TRA"),
]

PS1 = "Sony - PlayStation"
PS1_GAMES = [
    ("Final Fantasy VII (USA) (Disc 1)", "Games", "SCUS-94163"),
    ("Final Fantasy VII (USA) (Disc 2)", "Games", "SCUS-94164"),
    ("Final Fantasy VII (USA) (Disc 3)", "Games", "SCUS-94165"),
    ("Final Fantasy VII (Japan) (Disc 1)", "Games", "SCPS-10020"),
    ("Final Fantasy VII (Japan) (Disc 2)", "Games", "SCPS-10021"),
    ("Final Fantasy VII (Japan) (Disc 3)", "Games", "SCPS-10022"),
    ("Resident Evil (USA)", "Games", "SLUS-00170"),
    ("Biohazard (Japan) (Rev 1)", "Games", "SLPS-00222"),
    ("Interactive CD Sampler Disc Volume 4 (USA)", "Demos", None),
]


def write_all(folder: Path) -> Path:
    """The usual made-up lists folder: NES, Game Boy and PlayStation lists, an
    older NES list in a subfolder, and two files that aren't lists."""
    nointro(folder, NES, "20240218-214640", NES_GAMES)
    nointro(folder / "old", NES, "20230101-000000", NES_GAMES[:2])
    nointro(folder, GB, "20240217-014117", GB_GAMES)
    redump(folder, PS1, "2026-06-15 11-55-46", PS1_GAMES)
    (folder / "notes.xml").write_text("<notes><note>not a list</note></notes>", encoding="utf-8")
    (folder / "broken.dat").write_text("<datafile><header><name>Half", encoding="utf-8")
    return folder
