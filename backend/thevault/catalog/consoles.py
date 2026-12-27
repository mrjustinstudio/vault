"""Every console The Vault covers, and the facts kept by hand.

Wikidata fills in the rest (launch dates per region, end date, units sold,
maker, before and after, photo). Each console is found on Wikidata through
its English Wikipedia article, which is more stable than a guessed id;
``qid`` pins the Wikidata item when the article lookup isn't enough.

Slugs match Arcadarr's platform slugs where Arcadarr has the system, so the
two can be matched later without a lookup table.

Kinds: home, handheld, hybrid (both), add-on (plugs into another console).
Generations follow the usual 1st to 9th split; add-ons take their host's.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ConsoleDef:
    slug: str
    name: str
    short: str
    maker: str
    kind: str
    generation: int
    media: str
    wikipedia: str
    qid: str | None = None
    aliases: tuple[str, ...] = field(default_factory=tuple)


KINDS = ("home", "handheld", "hybrid", "add-on")

C = ConsoleDef
# fmt: off
CONSOLES: tuple[ConsoleDef, ...] = (
    # 1st generation
    C("odyssey", "Magnavox Odyssey", "Odyssey", "Magnavox", "home", 1, "Game cards", "Magnavox Odyssey"),
    # 2nd generation
    C("channelf", "Fairchild Channel F", "Channel F", "Fairchild", "home", 2, "Cartridge", "Fairchild Channel F"),
    C("a2600", "Atari 2600", "2600", "Atari", "home", 2, "Cartridge", "Atari 2600", aliases=("Atari VCS",)),
    C("odyssey2", "Magnavox Odyssey 2", "Odyssey 2", "Magnavox", "home", 2, "Cartridge", "Magnavox Odyssey 2",
      aliases=("Videopac G7000", "Odyssey²")),
    C("astrocade", "Bally Astrocade", "Astrocade", "Bally", "home", 2, "Cartridge", "Astrocade"),
    C("intellivision", "Intellivision", "INTV", "Mattel", "home", 2, "Cartridge", "Intellivision"),
    C("arcadia2001", "Arcadia 2001", "Arcadia", "Emerson", "home", 2, "Cartridge", "Arcadia 2001"),
    C("a5200", "Atari 5200", "5200", "Atari", "home", 2, "Cartridge", "Atari 5200"),
    C("coleco", "ColecoVision", "CV", "Coleco", "home", 2, "Cartridge", "ColecoVision"),
    C("vectrex", "Vectrex", "Vectrex", "GCE", "home", 2, "Cartridge", "Vectrex"),
    C("microvision", "Microvision", "Microvision", "Milton Bradley", "handheld", 2, "Cartridge", "Microvision"),
    C("gameandwatch", "Game & Watch", "G&W", "Nintendo", "handheld", 2, "Built in", "Game & Watch"),
    # 3rd generation
    C("nes", "Nintendo Entertainment System", "NES", "Nintendo", "home", 3, "Cartridge",
      "Nintendo Entertainment System", aliases=("Famicom", "Family Computer")),
    C("famicom_fds", "Famicom Disk System", "FDS", "Nintendo", "add-on", 3, "Disk", "Famicom Disk System"),
    C("sg1000", "SG-1000", "SG-1000", "Sega", "home", 3, "Cartridge", "SG-1000"),
    C("sms", "Master System", "SMS", "Sega", "home", 3, "Cartridge and card", "Master System",
      aliases=("Sega Mark III",)),
    C("a7800", "Atari 7800", "7800", "Atari", "home", 3, "Cartridge", "Atari 7800"),
    # 4th generation
    C("pcengine", "TurboGrafx-16 / PC Engine", "TG-16", "NEC", "home", 4, "HuCard", "TurboGrafx-16",
      aliases=("PC Engine",)),
    C("pcecd", "TurboGrafx-CD / PC Engine CD", "TG-CD", "NEC", "add-on", 4, "CD", "TurboGrafx-CD",
      aliases=("PC Engine CD-ROM²",)),
    C("md", "Mega Drive / Genesis", "Genesis", "Sega", "home", 4, "Cartridge", "Sega Genesis",
      aliases=("Mega Drive",)),
    C("megacd", "Sega CD / Mega-CD", "Sega CD", "Sega", "add-on", 4, "CD", "Sega CD", aliases=("Mega-CD",)),
    C("32x", "Sega 32X", "32X", "Sega", "add-on", 4, "Cartridge", "32X"),
    C("snes", "Super Nintendo Entertainment System", "SNES", "Nintendo", "home", 4, "Cartridge",
      "Super Nintendo Entertainment System", aliases=("Super Famicom",)),
    C("neogeo", "Neo Geo AES", "Neo Geo", "SNK", "home", 4, "Cartridge", "Neo Geo",
      qid="Q64428080"),  # the AES itself; the article covers the arcade board too
    C("cdi", "Philips CD-i", "CD-i", "Philips", "home", 4, "CD", "CD-i"),
    C("gb", "Game Boy", "GB", "Nintendo", "handheld", 4, "Cartridge", "Game Boy"),
    C("lynx", "Atari Lynx", "Lynx", "Atari", "handheld", 4, "Cartridge", "Atari Lynx"),
    C("gg", "Game Gear", "GG", "Sega", "handheld", 4, "Cartridge", "Game Gear"),
    C("turboexpress", "TurboExpress", "TurboExpress", "NEC", "handheld", 4, "HuCard", "TurboExpress",
      aliases=("PC Engine GT",)),
    # 5th generation
    C("3do", "3DO Interactive Multiplayer", "3DO", "Panasonic", "home", 5, "CD", "3DO"),
    C("jaguar", "Atari Jaguar", "Jaguar", "Atari", "home", 5, "Cartridge", "Atari Jaguar"),
    C("saturn", "Sega Saturn", "Saturn", "Sega", "home", 5, "CD", "Sega Saturn"),
    C("ps1", "PlayStation", "PS1", "Sony", "home", 5, "CD", "PlayStation (console)", aliases=("PSX", "PS one")),
    C("n64", "Nintendo 64", "N64", "Nintendo", "home", 5, "Cartridge", "Nintendo 64"),
    C("n64dd", "64DD", "64DD", "Nintendo", "add-on", 5, "Disk", "64DD"),
    C("pcfx", "PC-FX", "PC-FX", "NEC", "home", 5, "CD", "PC-FX"),
    C("neogeocd", "Neo Geo CD", "Neo Geo CD", "SNK", "home", 5, "CD", "Neo Geo CD"),
    C("cd32", "Amiga CD32", "CD32", "Commodore", "home", 5, "CD", "Amiga CD32"),
    C("vboy", "Virtual Boy", "VB", "Nintendo", "handheld", 5, "Cartridge", "Virtual Boy"),
    C("gbc", "Game Boy Color", "GBC", "Nintendo", "handheld", 5, "Cartridge", "Game Boy Color"),
    C("ngp", "Neo Geo Pocket", "NGP", "SNK", "handheld", 5, "Cartridge", "Neo Geo Pocket",
      qid="Q939881"),  # the article belongs to the Color item on Wikidata
    C("ngpc", "Neo Geo Pocket Color", "NGPC", "SNK", "handheld", 5, "Cartridge", "Neo Geo Pocket",
      qid="Q1977455"),  # no article of its own: it shares the Neo Geo Pocket one
    C("ws", "WonderSwan", "WS", "Bandai", "handheld", 5, "Cartridge", "WonderSwan"),
    C("wsc", "WonderSwan Color", "WSC", "Bandai", "handheld", 5, "Cartridge", "WonderSwan Color"),
    C("gamecom", "Game.com", "Game.com", "Tiger Electronics", "handheld", 5, "Cartridge", "Game.com"),
    # 6th generation
    C("dreamcast", "Dreamcast", "DC", "Sega", "home", 6, "GD-ROM disc", "Dreamcast"),
    C("ps2", "PlayStation 2", "PS2", "Sony", "home", 6, "DVD and CD", "PlayStation 2"),
    C("gamecube", "GameCube", "GC", "Nintendo", "home", 6, "Mini disc", "GameCube"),
    C("xbox", "Xbox", "Xbox", "Microsoft", "home", 6, "DVD", "Xbox (console)"),
    C("gba", "Game Boy Advance", "GBA", "Nintendo", "handheld", 6, "Cartridge", "Game Boy Advance"),
    C("ngage", "N-Gage", "N-Gage", "Nokia", "handheld", 6, "Memory card", "N-Gage"),
    C("pokemini", "Pokémon Mini", "Poké Mini", "Nintendo", "handheld", 6, "Cartridge", "Pokémon Mini"),
    # 7th generation
    C("xbox360", "Xbox 360", "X360", "Microsoft", "home", 7, "DVD", "Xbox 360"),
    C("ps3", "PlayStation 3", "PS3", "Sony", "home", 7, "Blu-ray", "PlayStation 3"),
    C("wii", "Wii", "Wii", "Nintendo", "home", 7, "Disc", "Wii"),
    C("nds", "Nintendo DS", "DS", "Nintendo", "handheld", 7, "Game card", "Nintendo DS"),
    C("psp", "PlayStation Portable", "PSP", "Sony", "handheld", 7, "UMD disc", "PlayStation Portable"),
    # 8th generation
    C("wiiu", "Wii U", "Wii U", "Nintendo", "home", 8, "Disc", "Wii U"),
    C("ps4", "PlayStation 4", "PS4", "Sony", "home", 8, "Blu-ray", "PlayStation 4"),
    C("xboxone", "Xbox One", "XB1", "Microsoft", "home", 8, "Blu-ray", "Xbox One"),
    C("switch", "Nintendo Switch", "Switch", "Nintendo", "hybrid", 8, "Game card", "Nintendo Switch"),
    C("3ds", "Nintendo 3DS", "3DS", "Nintendo", "handheld", 8, "Game card", "Nintendo 3DS"),
    C("vita", "PlayStation Vita", "Vita", "Sony", "handheld", 8, "Game card", "PlayStation Vita"),
    # 9th generation
    C("ps5", "PlayStation 5", "PS5", "Sony", "home", 9, "Blu-ray", "PlayStation 5"),
    C("xboxseries", "Xbox Series X/S", "Series X/S", "Microsoft", "home", 9, "Blu-ray",
      "Xbox Series X and Series S"),
    C("switch2", "Nintendo Switch 2", "Switch 2", "Nintendo", "hybrid", 9, "Game card", "Nintendo Switch 2"),
)
# fmt: on
del C

BY_SLUG: dict[str, ConsoleDef] = {c.slug: c for c in CONSOLES}
