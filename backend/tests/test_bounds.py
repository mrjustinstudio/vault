"""Every whole number the API takes has bounds (api/bounds.py), and a number
too big for SQLite gets a 422, never a 500 (quality.yml's Schemathesis run
found eight routes that crashed)."""

import re

from thevault.api.bounds import DB_MAX
from thevault.main import create_app

from .conftest import make_user

TOO_BIG = DB_MAX + 1
TOO_SMALL = -(2**100)


def _integers(schema, comps, where, seen=frozenset()):
    """(where, the integer's schema) for every integer in a schema."""
    if not isinstance(schema, dict):
        return
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        if name not in seen:
            yield from _integers(comps[name], comps, f"{where}<{name}>", seen | {name})
        return
    if schema.get("type") == "integer":
        yield where, schema
    for key in ("anyOf", "oneOf", "allOf"):
        for sub in schema.get(key, []):
            yield from _integers(sub, comps, where, seen)
    for name, sub in schema.get("properties", {}).items():
        yield from _integers(sub, comps, f"{where}.{name}", seen)
    if "items" in schema:
        yield from _integers(schema["items"], comps, f"{where}[]", seen)


def _all_integers():
    api = create_app().openapi()
    comps = api.get("components", {}).get("schemas", {})
    for path, ops in api["paths"].items():
        for method, op in ops.items():
            for p in op.get("parameters", []):
                for where, s in _integers(p.get("schema", {}), comps, f"{p['in']}:{p['name']}"):
                    yield method, path, where, s, p
            for content in op.get("requestBody", {}).get("content", {}).values():
                for where, s in _integers(content.get("schema", {}), comps, "body"):
                    yield method, path, where, s, None


def test_every_integer_has_both_bounds_within_sqlite():
    found = list(_all_integers())
    assert len(found) >= 15
    unbounded = [
        f"{m.upper()} {path} {where}"
        for m, path, where, s, _ in found
        if "minimum" not in s
        or "maximum" not in s
        or not s["minimum"] >= -DB_MAX
        or not s["maximum"] <= DB_MAX
    ]
    assert unbounded == []
    # Exact whole numbers: a float maximum would round DB_MAX up past it.
    assert all(isinstance(s["maximum"], int) or s["maximum"] < 2**53 for *_, s, _ in found)


def test_numbers_too_big_for_the_database_answer_422(admin_client):
    make_user(admin_client, "kid", "first password 1", must_change_password=False)
    called = 0
    for method, path, _where, _, param in _all_integers():
        if param is None:
            continue
        for odd in (TOO_BIG, TOO_SMALL):
            url = path
            query = {}
            if param["in"] == "path":
                url = path.replace("{" + param["name"] + "}", str(odd))
            else:
                query[param["name"]] = str(odd)
            # Any other path parts get a plain value.
            url = re.sub(r"\{[^}]+\}", "1", url)
            r = admin_client.request(method.upper(), url, params=query, json={} if method != "get" else None)
            assert r.status_code == 422, f"{method.upper()} {url} {query}: {r.status_code} {r.text[:200]}"
            called += 1
    assert called >= 30
    # The import's game ids are body numbers.
    for odd in (TOO_BIG, TOO_SMALL, 0):
        r = admin_client.post("/api/me/import/save", json={"items": [{"game_id": odd, "mark": "own"}]})
        assert r.status_code == 422, r.text
