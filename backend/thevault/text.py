"""Small text helpers shared by the loaders and pages."""

from __future__ import annotations

import operator
import re
import unicodedata
from itertools import accumulate, count

_NOT_WORD = re.compile(r"[^a-z0-9]+")
# A JSON string, or one left open at the end; always matches from its
# quote on, so the whole body is gone through once.
_JSON_STRING = re.compile(rb'"(?:[^"\\]|\\.)*+"?', re.S)
_NOT_BRACKETS = bytes(c for c in range(256) if c not in b"[]{}")
_BRACKET_STEP = bytes.maketrans(b"[{]}", b"\x02\x02\x00\x00")


def json_depth(body: bytes) -> int:
    """How deep a JSON body's brackets go, leaving out any inside strings,
    without reading it. Python 3.14 and later read JSON nested millions
    deep, so what comes from outside is measured before it's read."""
    brackets = _JSON_STRING.sub(b"", body).translate(None, _NOT_BRACKETS)
    if not brackets:
        return 0
    # An opener counts 2 and a closer 0, so the running total less the
    # number of brackets so far is the depth at each one.
    return max(map(operator.sub, accumulate(brackets.translate(_BRACKET_STEP)), count(1)))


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
