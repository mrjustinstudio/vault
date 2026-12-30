"""No request body over 1 MB is read, signed in or not, except the uploads
and saving a whole imported list, which have their own limits."""

from __future__ import annotations

from thevault.api import imports as imports_api
from thevault.services import backups, importing


def _big(n: int) -> bytes:
    return b'{"username": "nobody", "password": "' + b"x" * n + b'"}'


def test_no_request_body_over_a_megabyte_is_read(client):
    """Anyone who reaches the server could send a body of any size, before
    signing in, and the server kept it all in memory."""
    for path in ("/api/auth/login", "/api/auth/setup"):
        r = client.post(path, content=_big(1024 * 1024 + 10), headers={"content-type": "application/json"})
        assert r.status_code == 413, (path, r.status_code)

    # Sent in pieces, with no length given beforehand: the same.
    def pieces():
        for _ in range(40):
            yield b"x" * 65536

    r = client.post("/api/auth/login", content=pieces(), headers={"content-type": "application/json"})
    assert r.status_code == 413

    # Everyday requests are far smaller and go through as before.
    r = client.post("/api/auth/login", json={"username": "nobody", "password": "wrong password 1"})
    assert r.status_code == 401


def test_the_uploads_keep_their_own_limits(admin_client):
    """A backup, a game list and a whole list to save are bigger than 1 MB;
    each still reaches its own route, which says in its own words when a
    file is too big."""
    two_mb = b"x" * (2 * 1024 * 1024)
    r = admin_client.post("/api/backups/upload", content=two_mb, headers={"content-type": "application/zip"})
    assert r.status_code != 413, r.text
    r = admin_client.post("/api/me/import/preview", content=two_mb, headers={"content-type": "text/csv"})
    assert r.status_code != 413, r.text

    # Saving a whole list: the most rows a list can have, under its limit.
    row = b'{"game_id": 2147483647, "mark": "own", "form": "shelf", "play": "finished", "rating": 100},'
    body = b'{"items": [' + row * (importing.MAX_ROWS - 1) + row[:-1] + b"]}"
    assert 1024 * 1024 < len(body) < imports_api.SAVE_MAX_BYTES
    r = admin_client.post("/api/me/import/save", content=body, headers={"content-type": "application/json"})
    assert r.status_code != 413, r.status_code
    r = admin_client.post(
        "/api/me/import/save",
        content=b'{"items": [' + b" " * imports_api.SAVE_MAX_BYTES + b"]}",
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413


def test_the_file_limits_are_the_routes_own(admin_client):
    """Past a file's own limit, the route says so in its own words; the
    general limit sits just above it."""
    assert backups.MAX_UPLOAD > 1024 * 1024
    big = b"x" * (importing.UPLOAD_MAX_BYTES + 1)
    r = admin_client.post("/api/me/import/preview", content=big, headers={"content-type": "text/csv"})
    assert r.status_code == 413
    assert "too big to be a game list" in r.json()["detail"]
