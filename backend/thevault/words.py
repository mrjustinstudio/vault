"""What the server says back to people (errors, check results) in the
language the page asked for, as on the website (frontend/src/i18n.js).

English is written in the code and is its own key:

    tr("No such user.")                          # the words now
    tr("Give {name}'s address and its key.", name=name)
    tr_n(3, "{n} game", "{n} games")             # by number
    keep("Owned")                                # marks words kept at module
                                                 # level; send them with tr()

The website sends its language as Accept-Language (api.js); RequestLanguage
keeps it for the request. Each other language is a file in thevault/locales/
(es.json, pt-BR.json): English → theirs, and for tr_n an object by plural
form under the key "one|other". The tests fail when a file lacks a word.
Log lines and what's stored stay English. Names of games, consoles and
companies are never translated.
"""

from __future__ import annotations

import ast
import json
import re
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

LOCALES = Path(__file__).resolve().parent / "locales"
VALUE = re.compile(r"\{(\w+)\}")
TAG = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$")

# The language this request asked for, or None (English).
LANGUAGE: ContextVar[str | None] = ContextVar("thevault_language", default=None)


def file_for(language: str | None) -> str | None:
    """The file for a language (es-MX): its own, else its language's (es),
    else Brazilian Portuguese for any Portuguese."""
    if not language:
        return None
    base = language.split("-")[0]
    for code in (language, base, "pt-BR" if base == "pt" else None):
        if code and code != "en" and (LOCALES / f"{code}.json").is_file():
            return code
    return None


@lru_cache(maxsize=16)
def _table(code: str | None) -> dict:
    if not code:
        return {}
    try:
        data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def plural_form(code: str | None, n: int) -> str:
    """CLDR's plural form for whole numbers in the languages The Vault comes
    in; French and Brazilian Portuguese count 0 as one."""
    lang = (code or "en").split("-")[0]
    if lang in ("fr", "pt"):
        return "one" if n in (0, 1) else "other"
    return "one" if n == 1 else "other"


def _fill(template: str, values: dict) -> str:
    return VALUE.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), template)


def words_in(language: str | None, text: str, **values) -> str:
    theirs = _table(file_for(language)).get(text)
    return _fill(theirs if isinstance(theirs, str) and theirs else text, values)


def tr(text: str, **values) -> str:
    """The words now, in this request's language."""
    return words_in(LANGUAGE.get(), text, **values)


def tr_n(count: int, one: str, other: str, **values) -> str:
    code = file_for(LANGUAGE.get())
    template = one if count == 1 else other
    theirs = _table(code).get(f"{one}|{other}")
    if isinstance(theirs, dict):
        template = theirs.get(plural_form(code, count)) or theirs.get("other") or template
    return _fill(template, {"n": f"{count:,}" if not code else f"{count:,}".replace(",", "."), **values})


def keep(text: str) -> str:
    """Marks words kept at module level, for tr() where they're sent."""
    return text


def from_header(value: str | None) -> str | None:
    """The first language of an Accept-Language header: "es-MX,es;q=0.9"
    → "es-MX"."""
    first = (value or "").split(",")[0].split(";")[0].strip()
    return first if TAG.match(first) else None


class RequestLanguage:
    """Sets LANGUAGE from each request's Accept-Language header."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        header = next((v for k, v in scope.get("headers", []) if k == b"accept-language"), b"")
        token = LANGUAGE.set(from_header(header.decode("latin-1")))
        try:
            await self.app(scope, receive, send)
        finally:
            LANGUAGE.reset(token)


HELPERS = {"tr": 1, "keep": 1, "words_in": 2, "tr_n": 2}


def keys_in_code(root: Path | None = None) -> set[str]:
    """Every key the code uses: tr("…"), keep("…"), words_in(lang, "…") and
    tr_n(n, "…", "…") as "one|other" (scripts/i18n_check.py and the tests
    read it)."""
    root = root or Path(__file__).resolve().parent
    found: set[str] = set()
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if name not in HELPERS:
                continue
            args = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if name == "keep" and len(node.args) != 1:
                continue
            if name in ("tr", "keep") and args:
                found.add(args[0])
            elif name == "words_in" and args:
                found.add(args[-1])
            elif name == "tr_n" and len(args) >= 2:
                found.add(f"{args[0]}|{args[1]}")
    return {k for k in found if re.search(r"[^\W\d_]", VALUE.sub("", k))}
