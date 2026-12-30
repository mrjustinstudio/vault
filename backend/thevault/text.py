"""Small text helpers shared by the loaders and pages."""

from __future__ import annotations

import re
import unicodedata

_NOT_WORD = re.compile(r"[^a-z0-9]+")


def slugify(text: str, limit: int = 120) -> str:
    """'Pokémon Mini' -> 'pokemon-mini'; 'Game & Watch' -> 'game-watch'."""
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    slug = _NOT_WORD.sub("-", ascii_text.lower()).strip("-")
    return slug[:limit].rstrip("-") or "item"


# Words that only say what kind of company it is, dropped from the end of a
# name before comparing: "Capcom Co., Ltd." is Capcom.
_COMPANY_WORDS = frozenset(
    "inc incorporated co company corp corporation ltd limited llc plc gmbh ag sa srl kk bv nv pty holdings group".split()
)


def name_key(name: str) -> str:
    """A name as two sources may both write it, for matching one to the
    other: 'Capcom Co., Ltd.' -> 'capcom'; 'The Legend of Zelda' ->
    'legend of zelda'; 'Pokémon' -> 'pokemon'."""
    ascii_text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    words = _NOT_WORD.sub(" ", ascii_text.replace("&", " and ")).split()
    while len(words) > 1 and words[-1] in _COMPANY_WORDS:
        words.pop()
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    return " ".join(words)
