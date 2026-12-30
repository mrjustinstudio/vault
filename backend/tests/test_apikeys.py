"""API keys: made and revoked by a signed-in admin, shown once, sent as X-Api-Key."""

from fastapi.testclient import TestClient

from .conftest import ADMIN, client_for, make_user, sign_in


def with_key(app, key: str) -> TestClient:
    c = client_for(app)
    c.headers["X-Api-Key"] = key
    return c


def test_a_key_is_shown_once_and_works_until_revoked(app, admin_client):
    r = admin_client.post("/api/api-keys", json={"name": "Dashboard"})
    assert r.status_code == 201
    made = r.json()
    key = made["key"]
    assert key.startswith("vault_") and len(key) > 40
    assert made["prefix"] == key[:10] and made["made_by"] == "Boss"
    assert made["created_at"].endswith("+00:00")

    listed = admin_client.get("/api/api-keys").json()
    assert listed["header"] == "X-Api-Key"
    assert [k["name"] for k in listed["keys"]] == ["Dashboard"]
    assert key not in str(listed)

    with with_key(app, key) as c:
        assert c.get("/api/consoles").status_code == 200
        assert c.get("/api/auth/status").json()["user"]["username"] == "Boss"
        assert c.get("/openapi.json").status_code == 200
    assert admin_client.get("/api/api-keys").json()["keys"][0]["last_used_at"] is not None

    with with_key(app, key + "x") as c:
        r = c.get("/api/consoles")
        assert r.status_code == 401 and r.json()["detail"] == "That API key isn't valid."

    assert admin_client.delete(f"/api/api-keys/{made['id']}").status_code == 204
    with with_key(app, key) as c:
        assert c.get("/api/consoles").status_code == 401
    assert admin_client.delete(f"/api/api-keys/{made['id']}").status_code == 404


def test_a_key_cannot_make_keys_change_passwords_or_restore(app, admin_client):
    key = admin_client.post("/api/api-keys", json={"name": "Script"}).json()["key"]
    kid = make_user(admin_client, "kid")
    with with_key(app, key) as c:
        assert c.post("/api/api-keys", json={"name": "Another"}).status_code == 403
        assert c.delete("/api/api-keys/1").status_code == 403
        assert (
            c.post(
                "/api/auth/password", json={"current_password": ADMIN["password"], "new_password": "x" * 20}
            ).status_code
            == 403
        )
        assert (
            c.post(f"/api/users/{kid['id']}/password", json={"password": "new password 12"}).status_code
            == 403
        )
        # It may keep copies of backups elsewhere, though.
        made = c.post("/api/backups")
        assert made.status_code == 201
        assert c.get(f"/api/backups/{made.json()['name']}").status_code == 200
        assert (
            c.post(f"/api/backups/{made.json()['name']}/restore", json={"confirm": True}).status_code == 403
        )
        assert c.post("/api/backups/upload", content=b"zip").status_code == 403


def test_a_key_stops_with_its_profile(app, admin_client):
    make_user(admin_client, "helper", role="admin", must_change_password=False)
    helper = sign_in(app, "helper", "first password 1")
    made = helper.post("/api/api-keys", json={"name": "Helper's script"}).json()
    with with_key(app, made["key"]) as c:
        assert c.get("/api/consoles").status_code == 200
    helper_id = next(u["id"] for u in admin_client.get("/api/users").json() if u["username"] == "helper")
    admin_client.patch(f"/api/users/{helper_id}", json={"is_active": False})
    with with_key(app, made["key"]) as c:
        assert c.get("/api/consoles").status_code == 401
    admin_client.delete(f"/api/users/{helper_id}")
    assert admin_client.get("/api/api-keys").json()["keys"] == []


def test_only_signed_in_admins_manage_keys(app, admin_client):
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/api-keys").status_code == 403
    assert kid.post("/api/api-keys", json={"name": "Mine"}).status_code == 403
    assert client_for(app).get("/api/api-keys").status_code == 401
    assert admin_client.post("/api/api-keys", json={"name": "  "}).status_code == 422


def test_the_api_description_names_the_key(admin_client):
    spec = admin_client.get("/openapi.json").json()
    schemes = spec["components"]["securitySchemes"]
    assert schemes["ApiKey"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-Api-Key",
        "description": "An API key from Settings > API. It acts as the admin who made it.",
    }
    assert schemes["Session"]["in"] == "cookie"
    assert "X-Api-Key" in spec["info"]["description"]
    assert {"ApiKey": []} in spec["paths"]["/api/consoles"]["get"]["security"]
