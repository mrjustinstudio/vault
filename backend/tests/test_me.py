"""Export my data and Delete my profile (STUDIO-GAPS.md, gap 8)."""

import json

from thevault import models
from thevault.db import SessionLocal

from .conftest import ADMIN, make_user, sign_in
from .test_plays import add_games, play


def mark(client, game, status):
    r = client.put(f"/api/consoles/nes/games/{game}/mark", json={"mark": status})
    assert r.status_code == 200, r.text


def test_export_has_only_my_own_data(app, admin_client):
    add_games()
    make_user(admin_client, "kid", must_change_password=False, display_name="Kiddo")
    kid = sign_in(app, "kid", "first password 1")
    mark(kid, "zelda", "own")
    mark(kid, "metroid", "want")
    assert (
        play(kid, "zelda", status="finished", started_on="2026-12-01", finished_on="2026-12-20").status_code
        == 200
    )
    # Someone else's marks and keys stay out of it.
    mark(admin_client, "tetris", "own")
    assert admin_client.post("/api/api-keys", json={"name": "Dashboard"}).status_code == 201

    r = kid.get("/api/me/export")
    assert r.status_code == 200
    assert r.headers["content-disposition"].startswith('attachment; filename="the-vault-kid-')
    assert r.headers["cache-control"] == "no-store"
    data = r.json()
    assert data["app"] == "The Vault"
    assert data["profile"]["user_name"] == "kid" and data["profile"]["display_name"] == "Kiddo"
    assert data["profile"]["role"] == "user" and data["profile"]["last_sign_in"]
    assert [(m["game"], m["mark"], m["form"]) for m in data["marks"]] == [
        ("Metroid", "want", None),
        ("The Legend of Zelda", "own", None),
    ]
    assert data["plays"] == [
        {
            "console": "Nintendo Entertainment System",
            "game": "The Legend of Zelda",
            "variant": None,
            "status": "finished",
            "started_on": "2026-12-01",
            "finished_on": "2026-12-20",
            "rating": None,
            "updated_at": data["plays"][0]["updated_at"],
        }
    ]
    assert data["api_keys"] == []
    text = json.dumps(data)
    assert "Tetris" not in text and "Boss" not in text and "Dashboard" not in text
    # Nothing secret, not even scrambled.
    assert "hash" not in text and "password_hash" not in text

    # The admin's own export lists their key by name only.
    keys = admin_client.get("/api/me/export").json()["api_keys"]
    assert [sorted(k) for k in keys] == [["last_used_at", "made_at", "name"]]


def test_export_needs_sign_in(client):
    assert client.get("/api/me/export").status_code == 401


def test_delete_my_profile(app, admin_client):
    add_games()
    made = make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    mark(kid, "zelda", "want")
    assert play(kid, "zelda", status="playing").status_code == 200

    r = kid.post("/api/me/delete", json={"password": "wrong one"})
    assert r.status_code == 400 and r.json()["detail"] == "That password isn't right."
    assert kid.get("/api/auth/status").json()["user"]["username"] == "kid"

    r = kid.post("/api/me/delete", json={"password": "first password 1"})
    assert r.status_code == 204
    # Signed out, and the profile and everything of it is gone.
    assert kid.get("/api/auth/status").json()["user"] is None
    assert admin_client.get(f"/api/users/{made['id']}").status_code == 404
    with SessionLocal() as db:
        assert db.query(models.Mark).count() == 0
        assert db.query(models.Play).count() == 0
    # The games themselves stay.
    assert admin_client.get("/api/consoles/nes/games/zelda").status_code == 200


def test_the_only_admin_cannot_delete_themself(app, admin_client):
    r = admin_client.post("/api/me/delete", json={"password": ADMIN["password"]})
    assert r.status_code == 409 and "only admin" in r.json()["detail"]
    # With a second admin, the first can go.
    make_user(admin_client, "helper", must_change_password=False, role="admin")
    assert admin_client.post("/api/me/delete", json={"password": ADMIN["password"]}).status_code == 204
    helper = sign_in(app, "helper", "first password 1")
    assert [u["username"] for u in helper.get("/api/users").json()] == ["helper"]


def test_an_api_key_cannot_delete_a_profile(admin_client):
    key = admin_client.post("/api/api-keys", json={"name": "Script"}).json()["key"]
    r = admin_client.post("/api/me/delete", json={"password": ADMIN["password"]}, headers={"X-Api-Key": key})
    assert r.status_code == 403
