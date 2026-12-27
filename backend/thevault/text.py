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
