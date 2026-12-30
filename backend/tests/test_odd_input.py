"""Odd input to every route in docs/openapi.json, signed in as an admin, never
answers 500.

quality.yml's Schemathesis run does this against a running copy, but leaves
out the routes that could end or weaken its own admin (signing out, ending
sign-ins, passwords, setup, sign-in, changing a user). Here each route gets
its own fresh database, so those are tried too. For every route: each path
and query parameter, then each body field, gets every value in ODD with the
rest left plausible, and then the body as a whole is replaced by odd bytes.
Nothing reaches the internet: every outside call fails as it would on a
copy with no way out.
"""

import asyncio
import json
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
from fastapi.exceptions import RequestValidationError

from thevault import main, models
from thevault.api import system as system_api
from thevault.db import SessionLocal
from thevault.sources import http as net

from .conftest import ADMIN, make_user, sign_in

API = json.loads((Path(__file__).parents[2] / "docs" / "openapi.json").read_text(encoding="utf-8"))
COMPONENTS = API.get("components", {}).get("schemas", {})
METHODS = ("get", "post", "put", "patch", "delete")
# Restart stops the process; it takes no input to vary anyway.
LEFT_OUT = {("post", "/api/system/restart")}

# quality.yml's Schemathesis run leaves these out (they can end or weaken its
# own admin), so this file is where they get odd input.
SCAN_LEAVES_OUT = {
    ("post", "/api/auth/logout"),
    ("post", "/api/auth/logout-everywhere"),
    ("delete", "/api/auth/sign-ins/{sign_in_id}"),
    ("post", "/api/auth/password"),
    ("post", "/api/auth/setup"),
    ("post", "/api/auth/login"),
    ("post", "/api/me/delete"),
    ("post", "/api/users/{user_id}/password"),
    ("patch", "/api/users/{user_id}"),
    ("delete", "/api/users/{user_id}"),
}

LONG = "x" * 100_000
ODD = [
    "",
    " ",
    "\x00",
    "a\x00b",
    LONG,
    "😀" * 2000,
    "../../../etc/passwd",
    "%00",
    "<script>alert(1)</script>",
    "'; DROP TABLE users; --",
    -1,
    0,
    2**31,
    2**63,
    10**40,
    -(10**40),
    1.5,
    True,
    None,
    [],
    {},
    ["x"],
    {"a": "b"},
]
# Raw bodies, sent as JSON whatever the route takes.
ODD_BODIES = [
    b"",
    b"not json",
    b"null",
    b"[]",
    b'"x"',
    b"1e999999",
    b"{",
    b'{"a": NaN}',
    b"\xff\xfe\xfd",
    b"[" * 50_000 + b"]" * 50_000,
    b'{"a":' * 20_000 + b"1" + b"}" * 20_000,
]


def _resolve(schema):
    while isinstance(schema, dict) and "$ref" in schema:
        schema = COMPONENTS[schema["$ref"].rsplit("/", 1)[-1]]
    return schema or {}


def plausible(schema, depth=0):
    """A value the route would likely take, so the odd one in its place gets
    past everything else."""
    schema = _resolve(schema)
    if depth > 6:
        return None
    if "enum" in schema:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    for key in ("anyOf", "oneOf"):
        if key in schema:
            options = [_resolve(s) for s in schema[key]]
            real = [s for s in options if s.get("type") != "null"] or options
            return plausible(real[0], depth + 1)
    if "allOf" in schema:
        return plausible(schema["allOf"][0], depth + 1)
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        return {name: plausible(sub, depth + 1) for name, sub in schema.get("properties", {}).items()}
    if kind == "array":
        return []
    if kind == "integer":
        return (
            max(int(schema.get("minimum", 1)), 1)
            if "maximum" not in schema
            else int(schema.get("minimum", 0))
        )
    if kind == "number":
        return 1.0
    if kind == "boolean":
        return True
    if kind == "string":
        if schema.get("format") == "date":
            return "2001-01-01"
        if schema.get("format") == "date-time":
            return "2001-01-01T00:00:00Z"
        return "a" * max(int(schema.get("minLength", 1)), 1)
    return None


def add_catalog() -> None:
    with SessionLocal() as db:
        nes = models.Console(
            slug="nes",
            name="Nintendo Entertainment System",
            short_name="NES",
            kind="home",
            generation=3,
            maker_name="Nintendo",
        )
        db.add(nes)
        db.flush()
        db.add(
            models.Game(
                console_id=nes.id,
                list_key="tetris",
                slug="tetris",
                title="Tetris",
                sort_title="tetris",
                regions="USA",
                in_na=True,
                source="nointro",
            )
        )
        db.commit()


def _no_internet(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("no way out to the internet", request=request)


def _operations():
    for path, ops in API["paths"].items():
        for method in METHODS:
            if method in ops and (method, path) not in LEFT_OUT:
                yield pytest.param(method, path, ops[method], id=f"{method.upper()} {path}")


@pytest.fixture
def world(app, admin_client, monkeypatch):
    """An admin signed in, a member, a console with a game, an API key, a
    backup and a sign-in to point path parameters at."""
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(_no_internet))
    monkeypatch.setattr(system_api, "_stop_process", lambda: None)
    add_catalog()
    kid = make_user(admin_client)
    sign_in(app, "kid", "first password 1")
    key = admin_client.post("/api/api-keys", json={"name": "odd"}).json()
    backup = admin_client.post("/api/backups", json={}).json()
    sign_ins = admin_client.get("/api/auth/sign-ins").json()
    known = {
        "slug": "nes",
        "game_slug": "tetris",
        "user_id": kid["id"],
        "key_id": key.get("id", 1),
        "name": backup.get("name", "none.zip"),
        "sign_in_id": (sign_ins[0]["id"] if isinstance(sign_ins, list) and sign_ins else 1),
    }
    return admin_client, known


def _params(op, where):
    return [p for p in op.get("parameters", []) if p.get("in") == where]


def _url(path, values):
    for name, value in values.items():
        path = path.replace("{" + name + "}", quote(str(value), safe=""))
    return path


def _base_path_values(op, known):
    values = {}
    for p in _params(op, "path"):
        schema = _resolve(p.get("schema", {}))
        values[p["name"]] = known.get(p["name"], plausible(schema))
    return values


def _body_schema(op):
    content = op.get("requestBody", {}).get("content", {})
    if "application/json" in content:
        return "json", _resolve(content["application/json"].get("schema", {}))
    if content:
        return next(iter(content)), {}
    return None, {}


def _as_text(value) -> str:
    return value if isinstance(value, str) else json.dumps(value)


@pytest.mark.parametrize(("method", "path", "op"), list(_operations()))
def test_odd_input_never_answers_500(world, method, path, op):
    client, known = world
    path_values = _base_path_values(op, known)
    query = {p["name"]: plausible(p.get("schema", {})) for p in _params(op, "query")}
    kind, schema = _body_schema(op)
    body = plausible(schema) if kind == "json" else None
    crashes = []
    answers = []

    def send(what, path_vals=path_values, params=query, json_body=body, raw=None, content_type=None):
        url = _url(path, path_vals)
        # httpx itself refuses a URL part over 64 KB.
        clean = {k: _as_text(v)[:8000] for k, v in params.items() if v is not None}
        try:
            if raw is not None:
                r = client.request(
                    method,
                    url,
                    params=clean,
                    content=raw,
                    headers={"Content-Type": content_type or "application/json"},
                )
            elif kind == "json" and method != "get":
                r = client.request(method, url, params=clean, json=json_body)
            elif kind:
                r = client.request(method, url, params=clean, content=b"odd", headers={"Content-Type": kind})
            else:
                r = client.request(method, url, params=clean)
        except Exception as e:  # the app raised instead of answering
            crashes.append(f"{what}: {type(e).__name__}: {str(e)[:200]}")
            return
        answers.append(r.status_code)
        if r.status_code >= 500:
            crashes.append(f"{what}: {r.status_code} {r.text[:200]}")
        if r.status_code in (401, 403) and client.get("/api/auth/status").json().get("user") is None:
            # A route that ended the admin's own sign-in (signing out, ending
            # sign-ins): sign in again so the rest of the run is still tried.
            relog = client.post("/api/auth/login", json=ADMIN)
            assert relog.status_code == 200, f"after {what}, signing in again failed: {relog.text}"

    send("plausible input")
    for name in path_values:
        for value in ODD:
            if value is None or value == "":
                continue  # an empty path part is another route
            send(f"path {name}={value!r:.40}", path_vals={**path_values, name: _as_text(value)[:8000]})
    for name in query:
        for value in ODD:
            send(f"query {name}={value!r:.40}", params={**query, name: value})
    if isinstance(body, dict):
        for name in body:
            for value in ODD:
                send(f"body {name}={value!r:.40}", json_body={**body, name: value})
    if kind or method != "get":
        for raw in ODD_BODIES:
            send(f"raw body {raw[:20]!r}", raw=raw, content_type=kind if kind not in (None, "json") else None)
    assert not crashes, "\n".join(crashes[:40])
    # Really tried, not turned away at the door as the scan once was.
    assert set(answers) - {401, 403}, f"every answer was {sorted(set(answers))}"


def test_the_routes_the_scan_leaves_out_are_tried_here():
    tried = {(p.values[0], p.values[1]) for p in _operations()}
    assert SCAN_LEAVES_OUT <= tried, SCAN_LEAVES_OUT - tried


def test_nan_and_infinity_in_a_body_answer_422(admin_client):
    # Python reads both from JSON, and FastAPI's own 422 repeated the input:
    # JSON can't hold NaN or infinity, so the answer couldn't be written (a 500).
    for raw in (b'{"name": NaN}', b'{"name": 1e999}', b'{"name": -Infinity}'):
        r = admin_client.post("/api/api-keys", content=raw, headers={"Content-Type": "application/json"})
        assert r.status_code == 422, (raw, r.status_code, r.text)
        assert r.json()["detail"], raw


def _nested(depth: int) -> list:
    deep: list = []
    for _ in range(depth):
        deep = [deep]
    return deep


def test_a_422_is_written_whatever_the_input_was():
    # Called directly, so it doesn't matter how deep this Python's JSON
    # reader goes: 3.15 reads 50,000 deep, and writing it back ran out of
    # stack. The answer never repeats the input, so nothing is walked.
    for odd in (_nested(50_000), float("nan"), float("inf"), b"\xff\xfe", {"a": _nested(50_000)}):
        error = {
            "loc": ("body", "name"),
            "msg": "Input should be a valid string",
            "type": "string_type",
            "input": odd,
            "ctx": {"error": ValueError("odd"), "deep": odd},
        }
        r = asyncio.run(main._odd_input(None, RequestValidationError([error])))
        assert r.status_code == 422
        assert json.loads(r.body) == {
            "detail": [
                {"loc": ["body", "name"], "msg": "Input should be a valid string", "type": "string_type"}
            ]
        }


def test_a_422_never_sends_back_what_was_typed(admin_client):
    r = admin_client.post("/api/users", json={"username": "kid", "password": ["a secret word"]})
    assert r.status_code == 422
    assert "a secret word" not in r.text
    assert all(set(e) == {"loc", "msg", "type"} for e in r.json()["detail"])
