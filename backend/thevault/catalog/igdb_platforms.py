"""Which IGDB platforms hold each console's games.

IGDB numbers its platforms; these are the ones for the consoles that have
game lists here. A console can take more than one (the NES and the Famicom
are separate on IGDB). Every reading checks the numbers against IGDB's own
platform list and shows the names it found on Settings > Game data, so a
wrong number is easy to spot. A console without numbers here is looked up by
name instead.
"""

from __future__ import annotations

# fmt: off
PLATFORMS: dict[str, tuple[int, ...]] = {
    "a2600": (59,), "a5200": (66,), "a7800": (60,), "lynx": (61,), "jaguar": (62,),
    "astrocade": (91,), "ws": (57,), "wsc": (123,), "coleco": (68,), "channelf": (127,),
    "vectrex": (70,), "odyssey2": (133,), "intellivision": (67,),
    "pcengine": (86,), "pcecd": (150,), "famicom_fds": (51,), "gameandwatch": (307,),
    "gb": (33,), "gbc": (22,), "gba": (24,), "nds": (20, 159), "3ds": (37, 137),
    "nes": (18, 99), "snes": (19, 58), "n64": (4,), "vboy": (87,), "pokemini": (166,),
    "ngp": (119,), "ngpc": (120,), "32x": (30,), "gg": (35,), "sms": (64,), "md": (29,),
    "sg1000": (84,), "megacd": (78,), "saturn": (32,), "ps1": (7,), "ps2": (8,), "ps3": (9,),
    "psp": (38,), "vita": (46,), "dreamcast": (23,), "gamecube": (21,), "wii": (5,),
    "wiiu": (41,), "xbox": (11,), "xbox360": (12,), "3do": (50,), "cdi": (117,),
    "pcfx": (274,), "neogeocd": (136,), "cd32": (114,), "neogeo": (80,), "ngage": (42,),
    "ps4": (48,), "ps5": (167,), "xboxone": (49,), "xboxseries": (169,), "switch": (130,),
    # Looked up by name: "arcadia2001", "n64dd", "gamecom", "switch2".
}
# fmt: on
