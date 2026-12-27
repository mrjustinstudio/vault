from .conftest import client_for, make_user, sign_in


def test_profiles_are_for_admins_only(app, admin_client):
    assert client_for(app).get("/api/users").status_code == 401
    make_user(admin_client, "kid", "first password 1", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/users").status_code == 403
    assert kid.post("/api/users", json={"username": "x2", "password": "whatever 123"}).status_code == 403


def test_create_and_list(admin_client):
    made = make_user(admin_client, "Grandma Jo", "first password 1", display_name=" Jo ")
    assert made["username"] == "Grandma Jo"
    assert made["display_name"] == "Jo"
    assert made["must_change_password"] is True
    assert made["role"] == "user"
    names = [u["username"] for u in admin_client.get("/api/users").json()]
    assert names == ["Boss", "Grandma Jo"]


def test_user_names_are_unique_ignoring_case_and_spacing(admin_client):
    make_user(admin_client, "Grandma Jo")
    r = admin_client.post("/api/users", json={"username": "grandma   JO", "password": "first password 1"})
    assert r.status_code == 409


def test_new_profile_password_is_checked(admin_client):
    r = admin_client.post("/api/users", json={"username": "kid", "password": "short"})
    assert r.status_code == 422
    r = admin_client.post("/api/users", json={"username": "kid", "password": "KID"})
    assert r.status_code == 422


def test_admin_resets_a_forgotten_password(app, admin_client):
    kid_id = make_user(admin_client, "kid", "first password 1", must_change_password=False)["id"]
    kid = sign_in(app, "kid", "first password 1")
    r = admin_client.post(f"/api/users/{kid_id}/password", json={"password": "temporary pass 2"})
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True
    assert kid.get("/api/system/status").status_code == 401
    again = sign_in(app, "kid", "temporary pass 2")
    assert again.get("/api/system/status").status_code == 403  # must pick their own first


def test_there_is_always_an_admin(app, admin_client):
    me = admin_client.get("/api/auth/status").json()["user"]["id"]
    assert admin_client.patch(f"/api/users/{me}", json={"role": "user"}).status_code == 409
    assert admin_client.patch(f"/api/users/{me}", json={"is_active": False}).status_code == 409
    assert admin_client.delete(f"/api/users/{me}").status_code == 409
    second = make_user(admin_client, "Helper", "first password 1", role="admin", must_change_password=False)
    assert admin_client.patch(f"/api/users/{me}", json={"role": "user"}).status_code == 200
    helper = sign_in(app, "Helper", "first password 1")
    assert helper.patch(f"/api/users/{second['id']}", json={"role": "user"}).status_code == 409
    assert helper.get("/api/users").status_code == 200


def test_update_and_remove(admin_client):
    kid_id = make_user(admin_client, "kid")["id"]
    r = admin_client.patch(f"/api/users/{kid_id}", json={"display_name": "The Kid"})
    assert r.json()["display_name"] == "The Kid"
    r = admin_client.patch(f"/api/users/{kid_id}", json={"display_name": None})
    assert r.json()["display_name"] is None
    assert admin_client.delete(f"/api/users/{kid_id}").status_code == 204
    assert admin_client.get(f"/api/users/{kid_id}").status_code == 404
    assert admin_client.delete(f"/api/users/{kid_id}").status_code == 404
