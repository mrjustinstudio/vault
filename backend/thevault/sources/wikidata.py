"""Wikidata, through its public SPARQL endpoint (no key; data is CC0).

Each function sends one query (or a few, in batches) and returns plain
Python values. Ids are bare Q-numbers ("Q8076"); dates are cut to the
precision Wikidata gives ("1983", "1983-07" or "1983-07-15").

Properties used: P577 publication date (with P291 place qualifier), P2669
discontinued date, P2664 units sold, P176 manufacturer, P155/P156 follows /
followed by, P1365/P1366 replaces / replaced by, P18 image, P154 logo,
P17 country, P571 inception, P178 developer, P123 publisher. Q7058673 is
"video game series".
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from urllib.parse import unquote

import httpx

from . import http as net

log = logging.getLogger(__name__)

ENDPOINT = "https://query.wikidata.org/sparql"
ENTITY = "http://www.wikidata.org/entity/"
FILE_PATH = "Special:FilePath/"
BATCH = 250

# Where a console came out, from the P291 qualifier on its release date.
REGION_OF_PLACE = {
    "Q17": "jp",  # Japan
    "Q30": "na",  # United States
    "Q49": "na",  # North America
    "Q16": "na",  # Canada
    "Q46": "eu",  # Europe
    "Q458": "eu",  # European Union
    "Q145": "eu",  # United Kingdom
    "Q142": "eu",  # France
    "Q183": "eu",  # Germany
    "Q38": "eu",  # Italy
    "Q29": "eu",  # Spain
    "Q55": "eu",  # Netherlands
}


def qid(uri: str | None) -> str | None:
    if not uri or not uri.startswith(ENTITY):
        return None
    return uri[len(ENTITY) :]


def commons_file(uri: str | None) -> str | None:
    """'http://commons.wikimedia.org/wiki/Special:FilePath/Atari%202600.jpg' -> 'Atari 2600.jpg'."""
    if not uri or FILE_PATH not in uri:
        return None
    return unquote(uri.split(FILE_PATH, 1)[1]).replace("_", " ") or None


def cut_date(value: str | None, precision: str | int | None) -> str | None:
    """'1983-07-15T00:00:00Z' at precision 9/10/11 -> '1983' / '1983-07' / '1983-07-15'."""
    if not value:
        return None
    try:
        prec = int(precision) if precision is not None else 11
    except ValueError:
        prec = 11
    text = value.lstrip("+")
    if len(text) < 10 or text.startswith("-") or prec < 9:
        return None
    return text[:4] if prec == 9 else text[:7] if prec == 10 else text[:10]


def literal(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"@en'


def sparql(http: httpx.Client, query: str) -> list[dict[str, str]]:
    """Run a query; each row is {variable: value} with only the bound ones."""
    data = net.get_json(
        http,
        ENDPOINT,
        method="POST",
        data={"query": query},
        headers={"Accept": "application/sparql-results+json"},
    )
    try:
        rows = data["results"]["bindings"]
    except (KeyError, TypeError) as e:
        raise net.SourceError("Wikidata's answer had no results in it") from e
    return [{k: v.get("value", "") for k, v in row.items()} for row in rows]


def _batches(items: list[str], size: int = BATCH) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def find_by_wikipedia(http: httpx.Client, titles: list[str]) -> dict[str, str]:
    """English Wikipedia article title -> Wikidata id, for the titles found."""
    out: dict[str, str] = {}
    for batch in _batches(sorted(set(titles))):
        values = " ".join(literal(t) for t in batch)
        rows = sparql(
            http,
            "SELECT ?item ?title WHERE { VALUES ?title { " + values + " } "
            "?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>; "
            "schema:name ?title . }",
        )
        for row in rows:
            item = qid(row.get("item"))
            if item and row.get("title"):
                out[row["title"]] = item
    return out


@dataclass
class ConsoleFacts:
    released: str | None = None
    released_na: str | None = None
    released_eu: str | None = None
    released_jp: str | None = None
    discontinued: str | None = None
    units_sold: int | None = None
    makers: list[str] = field(default_factory=list)
    follows: str | None = None
    followed_by: str | None = None
    image: str | None = None
    wikipedia_title: str | None = None


def _earlier(a: str | None, b: str | None) -> str | None:
    if not a:
        return b
    if not b:
        return a
    # Compare on the shared precision; keep the more precise one on a tie.
    n = min(len(a), len(b))
    if a[:n] != b[:n]:
        return a if a[:n] < b[:n] else b
    return a if len(a) >= len(b) else b


def _later(a: str | None, b: str | None) -> str | None:
    """The later of two dates of any precision (on a tie, the more precise)."""
    if not a:
        return b
    if not b:
        return a
    n = min(len(a), len(b))
    if a[:n] != b[:n]:
        return a if a[:n] > b[:n] else b
    return a if len(a) >= len(b) else b


def console_facts(http: httpx.Client, ids: list[str]) -> dict[str, ConsoleFacts]:
    """Dates, units sold, makers, before/after and photo for console items."""
    out: dict[str, ConsoleFacts] = {i: ConsoleFacts() for i in ids}
    for batch in _batches(ids):
        values = " ".join(f"wd:{i}" for i in batch)
        rows = sparql(
            http,
            "SELECT ?item ?date ?prec ?place ?disc ?discPrec ?units ?maker ?follows ?followedBy "
            "?image ?title WHERE { VALUES ?item { " + values + " } "
            "{ ?item p:P577 ?st . ?st psv:P577 [ wikibase:timeValue ?date; wikibase:timePrecision ?prec ] . "
            "OPTIONAL { ?st pq:P291 ?place } } "
            "UNION { ?item p:P2669/psv:P2669 [ wikibase:timeValue ?disc; wikibase:timePrecision ?discPrec ] } "
            "UNION { ?item wdt:P2664 ?units } "
            "UNION { ?item wdt:P176 ?maker } "
            "UNION { ?item wdt:P155|wdt:P1365 ?follows } "
            "UNION { ?item wdt:P156|wdt:P1366 ?followedBy } "
            "UNION { ?item wdt:P18 ?image } "
            "UNION { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>; "
            "schema:name ?title } }",
        )
        for row in rows:
            facts = out.get(qid(row.get("item")) or "")
            if facts is None:
                continue
            if "date" in row:
                day = cut_date(row["date"], row.get("prec"))
                facts.released = _earlier(facts.released, day)
                region = REGION_OF_PLACE.get(qid(row.get("place")) or "")
                if region:
                    attr = f"released_{region}"
                    setattr(facts, attr, _earlier(getattr(facts, attr), day))
            if "disc" in row:
                # One date per region at times: the console ended when the last one did.
                facts.discontinued = _later(facts.discontinued, cut_date(row["disc"], row.get("discPrec")))
            if "units" in row:
                try:
                    units = int(float(row["units"]))
                except ValueError:
                    units = None
                if units and units > (facts.units_sold or 0):
                    facts.units_sold = units
            if "maker" in row:
                maker = qid(row["maker"])
                if maker and maker not in facts.makers:
                    facts.makers.append(maker)
            if "follows" in row:
                facts.follows = facts.follows or qid(row["follows"])
            if "followedBy" in row:
                facts.followed_by = facts.followed_by or qid(row["followedBy"])
            if "image" in row:
                facts.image = facts.image or commons_file(row["image"])
            if "title" in row:
                facts.wikipedia_title = facts.wikipedia_title or row["title"]
    return out


@dataclass
class CompanyFacts:
    name: str
    country: str | None = None
    founded: str | None = None
    logo: str | None = None
    wikipedia_title: str | None = None


def company_facts(http: httpx.Client, ids: list[str]) -> dict[str, CompanyFacts]:
    """Name, country, founding date, logo and article for company items.
    Items with no English name are left out."""
    out: dict[str, CompanyFacts] = {}
    for batch in _batches(sorted(set(ids))):
        values = " ".join(f"wd:{i}" for i in batch)
        rows = sparql(
            http,
            "SELECT ?c ?name ?countryName ?founded ?prec ?logo ?title WHERE { VALUES ?c { " + values + " } "
            "?c rdfs:label ?name . FILTER(LANG(?name) = 'en') "
            "OPTIONAL { ?c wdt:P17 ?country . ?country rdfs:label ?countryName . "
            "FILTER(LANG(?countryName) = 'en') } "
            "OPTIONAL { ?c p:P571/psv:P571 [ wikibase:timeValue ?founded; wikibase:timePrecision ?prec ] } "
            "OPTIONAL { ?c wdt:P154 ?logo } "
            "OPTIONAL { ?article schema:about ?c; schema:isPartOf <https://en.wikipedia.org/>; "
            "schema:name ?title } }",
        )
        for row in rows:
            cid = qid(row.get("c"))
            if not cid or not row.get("name"):
                continue
            facts = out.setdefault(cid, CompanyFacts(name=row["name"]))
            facts.country = facts.country or row.get("countryName") or None
            founded = cut_date(row.get("founded"), row.get("prec"))
            facts.founded = _earlier(facts.founded, founded)
            facts.logo = facts.logo or commons_file(row.get("logo"))
            facts.wikipedia_title = facts.wikipedia_title or row.get("title") or None
    return out


@dataclass
class SeriesFacts:
    name: str
    wikipedia_title: str
    started: str | None = None
    developers: list[str] = field(default_factory=list)
    publishers: list[str] = field(default_factory=list)


def game_series(http: httpx.Client) -> dict[str, SeriesFacts]:
    """Every video game series that has an English Wikipedia article."""
    rows = sparql(
        http,
        "SELECT ?s ?name ?title ?start ?prec ?dev ?pub WHERE { "
        "?s wdt:P31 wd:Q7058673 . "
        "?article schema:about ?s; schema:isPartOf <https://en.wikipedia.org/>; schema:name ?title . "
        "?s rdfs:label ?name . FILTER(LANG(?name) = 'en') "
        "OPTIONAL { ?s p:P571/psv:P571 [ wikibase:timeValue ?start; wikibase:timePrecision ?prec ] } "
        "OPTIONAL { ?s wdt:P178 ?dev } "
        "OPTIONAL { ?s wdt:P123 ?pub } }",
    )
    out: dict[str, SeriesFacts] = {}
    for row in rows:
        sid = qid(row.get("s"))
        if not sid or not row.get("name") or not row.get("title"):
            continue
        facts = out.setdefault(sid, SeriesFacts(name=row["name"], wikipedia_title=row["title"]))
        facts.started = _earlier(facts.started, cut_date(row.get("start"), row.get("prec")))
        for key, bucket in (("dev", facts.developers), ("pub", facts.publishers)):
            company = qid(row.get(key))
            if company and company not in bucket:
                bucket.append(company)
    return out
