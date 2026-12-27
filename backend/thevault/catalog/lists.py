"""Which No-Intro and Redump lists hold each console's games.

Names are the ``<name>`` in a list's header, without the date its file name
carries. Where one console has the same games in several lists (headered
and headerless, encrypted and decrypted, two byte orders), only one is
named, so no game shows up twice. A console with no list here, or whose
list isn't in the folder, simply has no game list yet.

Disc systems come from Redump's lists; cartridge, card and download-free
systems from No-Intro's.
"""

from __future__ import annotations

# fmt: off
LISTS: dict[str, tuple[str, ...]] = {
    # No-Intro
    "a2600": ("Atari - 2600",),
    "a5200": ("Atari - 5200",),
    "a7800": ("Atari - 7800",),
    "lynx": ("Atari - Lynx (LYX)",),
    "jaguar": ("Atari - Jaguar (J64)",),
    "astrocade": ("Bally - Astrocade",),
    "ws": ("Bandai - WonderSwan",),
    "wsc": ("Bandai - WonderSwan Color",),
    "coleco": ("Coleco - ColecoVision",),
    "arcadia2001": ("Emerson - Arcadia 2001",),
    "channelf": ("Fairchild - Channel F",),
    "vectrex": ("GCE - Vectrex",),
    "odyssey2": ("Magnavox - Odyssey 2",),
    "intellivision": ("Mattel - Intellivision",),
    "pcengine": ("NEC - PC Engine - TurboGrafx-16",),
    "famicom_fds": ("Nintendo - Family Computer Disk System (FDS)",),
    "gameandwatch": ("Nintendo - Game & Watch",),
    "gb": ("Nintendo - Game Boy",),
    "gbc": ("Nintendo - Game Boy Color",),
    "gba": ("Nintendo - Game Boy Advance",),
    "nds": (
        "Nintendo - Nintendo DS (Decrypted)",
        "Nintendo - Nintendo DSi (Decrypted)",
        "Nintendo - Nintendo DS (DSvision SD cards)",
    ),
    "3ds": ("Nintendo - Nintendo 3DS (Decrypted)", "Nintendo - New Nintendo 3DS (Decrypted)"),
    "nes": ("Nintendo - Nintendo Entertainment System (Headered)",),
    "snes": ("Nintendo - Super Nintendo Entertainment System",),
    "n64": ("Nintendo - Nintendo 64 (BigEndian)",),
    "n64dd": ("Nintendo - Nintendo 64DD",),
    "vboy": ("Nintendo - Virtual Boy",),
    "pokemini": ("Nintendo - Pokemon Mini",),
    "ngp": ("SNK - NeoGeo Pocket",),
    "ngpc": ("SNK - NeoGeo Pocket Color",),
    "32x": ("Sega - 32X",),
    "gg": ("Sega - Game Gear",),
    "sms": ("Sega - Master System - Mark III",),
    "md": ("Sega - Mega Drive - Genesis",),
    "sg1000": ("Sega - SG-1000",),
    "gamecom": ("Tiger - Game.com",),
    "vita": ("Sony - PlayStation Vita",),
    # Redump
    "ps1": ("Sony - PlayStation",),
    "ps2": ("Sony - PlayStation 2",),
    "ps3": ("Sony - PlayStation 3",),
    "psp": ("Sony - PlayStation Portable",),
    "saturn": ("Sega - Saturn",),
    "dreamcast": ("Sega - Dreamcast",),
    "megacd": ("Sega - Mega CD & Sega CD",),
    "gamecube": ("Nintendo - GameCube",),
    "wii": ("Nintendo - Wii",),
    "wiiu": ("Nintendo - Wii U",),
    "xbox": ("Microsoft - Xbox",),
    "xbox360": ("Microsoft - Xbox 360",),
    "3do": ("Panasonic - 3DO Interactive Multiplayer",),
    "cdi": ("Philips - CD-i",),
    "pcecd": ("NEC - PC Engine CD & TurboGrafx CD",),
    "pcfx": ("NEC - PC-FX & PC-FXGA",),
    "neogeocd": ("SNK - Neo Geo CD",),
    "cd32": ("Commodore - Amiga CD32",),
}
# fmt: on

# List name -> console slug.
CONSOLE_OF: dict[str, str] = {name: slug for slug, names in LISTS.items() for name in names}
