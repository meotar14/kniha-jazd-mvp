"""0.8.0 B6: /users (admin only), self-protection, reserved and ASCII names, password handling."""
import logging
import re

import pytest
from sqlalchemy import select

from app import auth, auth_routes, models, sessions
from auth_helpers import ADMIN_PASSWORD, USER_PASSWORD, anon_client, login, logged_in_client, make_user
from conftest import TEST_AUTH_HEADERS, TEST_PASSWORD, TEST_USERNAME

NEW_PW = "Vygenerovane-Heslo-16"
USER_FIELDS = {"id", "name", "display_name", "role", "is_active", "must_change_password", "last_login_at", "created_at", "locked_for_seconds"}
NOT_ADMIN = {"detail": "Na túto akciu treba oprávnenie správcu."}


@pytest.fixture(autouse=True)
def _fast(fast_hashing, monkeypatch):
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 0)


@pytest.fixture
def admin(client, db):
    make_user(db, "boss", "admin", password=ADMIN_PASSWORD)
    return logged_in_client("boss", ADMIN_PASSWORD)


@pytest.fixture
def emergency(client):
    return logged_in_client(TEST_USERNAME, TEST_PASSWORD)


def body(**kw):
    data = {"name": "anna", "display_name": "Anna Nováková", "role": "user", "password": NEW_PW}
    data.update(kw)
    return data


def test_list_shows_emergency_row_and_users_without_secrets(admin, db):
    make_user(db, "anna")
    r = admin.get("/users")
    assert r.status_code == 200
    data = r.json()
    assert data["emergency"] == {"name": TEST_USERNAME}
    assert [u["name"] for u in data["users"]] == ["boss", "anna"]
    assert all(set(u) == USER_FIELDS for u in data["users"])
    assert "scrypt" not in r.text and "password" not in r.text.replace("must_change_password", "")


def test_emergency_admin_can_manage_users(emergency):
    assert emergency.get("/users").status_code == 200
    r = emergency.post("/users", json=body())
    assert r.status_code == 201


def test_basic_emergency_can_manage_users_too(client):
    assert anon_client().get("/users", headers=TEST_AUTH_HEADERS).status_code == 200


def test_create_user_201_forces_a_password_change_and_the_new_user_can_log_in(admin, db):
    r = admin.post("/users", json=body())
    assert r.status_code == 201
    user = r.json()
    assert set(user) == USER_FIELDS
    assert (user["name"], user["display_name"], user["role"], user["is_active"], user["must_change_password"], user["locked_for_seconds"]) == (
        "anna", "Anna Nováková", "user", True, True, 0)
    assert user["last_login_at"] is None and user["created_at"]
    assert NEW_PW not in r.text and "scrypt" not in r.text
    row = db.execute(select(models.User).where(models.User.name == "anna")).scalar_one()
    assert row.password_hash.startswith("scrypt$") and NEW_PW not in row.password_hash
    c = anon_client()
    lr = login(c, "anna", NEW_PW)
    assert lr.status_code == 200 and lr.json()["must_change_password"] is True


def test_display_name_defaults_to_the_name(admin):
    r = admin.post("/users", json={"name": "bob.k", "role": "admin", "password": NEW_PW})
    assert r.status_code == 201 and r.json()["display_name"] == "bob.k" and r.json()["role"] == "admin"
    r = admin.post("/users", json=body(name="carl", display_name=None))
    assert r.json()["display_name"] == "carl"


@pytest.mark.parametrize("name", ["abc", "a.b_c-d", "A1B2C3", "x" * 32, "Anna.Nova-kova_1"])
def test_valid_names(admin, name):
    assert admin.post("/users", json=body(name=name)).status_code == 201


@pytest.mark.parametrize("name", ["ab", "x" * 33, "žaneta", "anna nova", "anna\n", "anna@x", "ａｎｎａｘ", "an/na", "", "   ", "ánna", "ann\u0000a", "ａnna"])
def test_invalid_names_are_400_with_the_rule(admin, name):
    r = admin.post("/users", json=body(name=name))
    assert r.status_code == 400
    assert r.json() == {"detail": "Meno môže obsahovať len písmená bez diakritiky, číslice, bodku, podčiarkovník a pomlčku (3 až 32 znakov)."}


def test_duplicate_name_is_409_after_casefold(admin, db):
    make_user(db, "Anna")
    for name in ("anna", "ANNA", "Anna"):
        r = admin.post("/users", json=body(name=name))
        assert r.status_code == 409 and r.json() == {"detail": "Meno už existuje."}


def test_emergency_name_is_reserved_after_casefold(admin):
    for name in (TEST_USERNAME, TEST_USERNAME.upper(), TEST_USERNAME.title()):
        r = admin.post("/users", json=body(name=name))
        assert r.status_code == 409 and r.json() == {"detail": "Toto meno je vyhradené pre núdzový účet."}


@pytest.mark.parametrize("pw", ["", "kratke-heslo-1", "x" * 14])
def test_short_password_is_400(admin, pw):
    r = admin.post("/users", json=body(password=pw))
    assert r.status_code == 400 and r.json() == {"detail": "Heslo musí mať aspoň 15 znakov."}
    assert "kratke" not in r.text


def test_overlong_password_is_400(admin):
    r = admin.post("/users", json=body(password="a" * 2000))
    assert r.status_code == 400


@pytest.mark.parametrize("role", ["root", "", None, 1, "ADMIN"])
def test_invalid_role_is_400(admin, role):
    assert admin.post("/users", json=body(role=role)).status_code == 400


@pytest.mark.parametrize("payload", [{}, {"name": 5}, [], "text", {"name": "anna", "password": 7, "role": "user"}])
def test_bad_shapes_are_400_and_never_echo(admin, payload):
    r = admin.post("/users", json=payload)
    assert r.status_code == 400 and "detail" in r.json()
    assert "input" not in r.text


def test_422_has_no_input_for_a_bad_path_id(admin):
    r = admin.put("/users/abc", json={"role": "user"})
    assert r.status_code == 422
    assert all("input" not in e and "ctx" not in e for e in r.json()["detail"])


# ---- update ---------------------------------------------------------------------------------------------------

def test_update_role_active_and_display_name(admin, db):
    u = make_user(db, "anna")
    r = admin.put(f"/users/{u.id}", json={"role": "admin", "is_active": False, "display_name": "  Anna K. "})
    assert r.status_code == 200
    assert (r.json()["role"], r.json()["is_active"], r.json()["display_name"]) == ("admin", False, "Anna K.")
    assert set(r.json()) == USER_FIELDS
    r = admin.put(f"/users/{u.id}", json={"is_active": True})
    assert r.json()["is_active"] is True and r.json()["role"] == "admin"


def test_update_empty_or_invalid_body_is_400_and_unknown_id_404(admin, db):
    u = make_user(db, "anna")
    assert admin.put(f"/users/{u.id}", json={}).status_code == 400
    assert admin.put(f"/users/{u.id}", json={"role": "boss"}).status_code == 400
    assert admin.put(f"/users/{u.id}", json={"is_active": "yes"}).status_code == 400
    assert admin.put("/users/9999", json={"role": "user"}).status_code == 404
    assert admin.put("/users/9999/password", json={"password": NEW_PW}).status_code == 404
    assert admin.delete("/users/9999").status_code == 404
    assert admin.post("/users/9999/unlock").status_code == 404


def test_disabling_a_user_ends_their_access_at_once(admin, db):
    u = make_user(db, "anna")
    c = logged_in_client("anna", USER_PASSWORD)
    assert c.get("/trips").status_code == 200
    admin.put(f"/users/{u.id}", json={"is_active": False})
    assert c.get("/trips").status_code == 401
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 401
    db.expire_all()
    assert db.execute(select(models.AuthSession).where(models.AuthSession.user_id == u.id)).first() is None  # explicit deletion


def test_demotion_applies_to_an_already_issued_cookie(client, db):
    admin_user = make_user(db, "second", "admin", password=ADMIN_PASSWORD)
    other = logged_in_client("second", ADMIN_PASSWORD)
    assert other.get("/users").status_code == 200
    boss = make_user(db, "boss", "admin", password=ADMIN_PASSWORD)
    bossc = logged_in_client("boss", ADMIN_PASSWORD)
    assert bossc.put(f"/users/{admin_user.id}", json={"role": "user"}).status_code == 200
    r = other.get("/users")
    assert r.status_code == 403 and r.json() == NOT_ADMIN
    assert other.get("/trips").status_code == 200  # still logged in as a plain user
    assert boss.id != admin_user.id


def test_an_admin_cannot_demote_or_disable_themselves(admin, db):
    me = db.execute(select(models.User).where(models.User.name == "boss")).scalar_one()
    expected = {"detail": "Sám seba nemôžeš vypnúť ani zmeniť na bežného používateľa."}
    for payload in ({"role": "user"}, {"is_active": False}, {"role": "user", "is_active": False}):
        r = admin.put(f"/users/{me.id}", json=payload)
        assert r.status_code == 400 and r.json() == expected
    assert admin.put(f"/users/{me.id}", json={"role": "admin", "is_active": True, "display_name": "Šéf"}).status_code == 200  # harmless change


def test_an_admin_cannot_delete_themselves(admin, db):
    me = db.execute(select(models.User).where(models.User.name == "boss")).scalar_one()
    r = admin.delete(f"/users/{me.id}")
    assert r.status_code == 400 and r.json() == {"detail": "Sám seba nemôžeš zmazať."}
    assert admin.get("/users").status_code == 200


# ---- password reset, unlock, delete ----------------------------------------------------------------------------

def test_password_reset_sets_must_change_and_ends_all_sessions(admin, db):
    u = make_user(db, "anna")
    c1, c2 = logged_in_client("anna", USER_PASSWORD), logged_in_client("anna", USER_PASSWORD)
    r = admin.put(f"/users/{u.id}/password", json={"password": NEW_PW})
    assert r.status_code == 204 and r.content == b""
    assert c1.get("/auth/session").status_code == 401 and c2.get("/auth/session").status_code == 401
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 401
    lr = login(anon_client(), "anna", NEW_PW)
    assert lr.status_code == 200 and lr.json()["must_change_password"] is True


def test_password_reset_validation(admin, db):
    u = make_user(db, "anna")
    r = admin.put(f"/users/{u.id}/password", json={"password": "kratke-heslo-1"})
    assert r.status_code == 400 and r.json() == {"detail": "Heslo musí mať aspoň 15 znakov."}
    assert admin.put(f"/users/{u.id}/password", json={}).status_code == 400
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 200


def test_unlock_clears_the_wait_and_list_shows_it(admin, db, monkeypatch):
    make_user(db, "anna")
    now = [500.0]
    monkeypatch.setattr(auth_routes, "monotonic", lambda: now[0])
    monkeypatch.setattr(auth, "monotonic", lambda: now[0])
    u = db.execute(select(models.User).where(models.User.name == "anna")).scalar_one()
    c = anon_client()
    for _ in range(10):
        now[0] += 1.5
        login(c, "anna", "ine-heslo-1234567")
    listed = {x["name"]: x for x in admin.get("/users").json()["users"]}
    assert 0 < listed["anna"]["locked_for_seconds"] <= 60
    assert login(c, "anna", USER_PASSWORD).status_code == 429
    r = admin.post(f"/users/{u.id}/unlock")
    assert r.status_code == 204
    assert admin.get("/users").json()["users"][-1]["locked_for_seconds"] == 0
    assert login(c, "anna", USER_PASSWORD).status_code == 200


def test_delete_removes_the_user_and_their_sessions_even_without_cascades(admin, db):
    u = make_user(db, "anna")
    c = logged_in_client("anna", USER_PASSWORD)
    uid = u.id
    r = admin.delete(f"/users/{uid}")
    assert r.status_code == 204
    db.expire_all()
    assert db.get(models.User, uid) is None
    assert db.execute(select(models.AuthSession).where(models.AuthSession.user_id == uid)).first() is None
    assert c.get("/trips").status_code == 401
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 401
    assert admin.post("/users", json=body(name="anna")).status_code == 201  # the name is free again


# ---- who may call it ---------------------------------------------------------------------------------------------

USER_ROUTES = [("GET", "/users", None), ("POST", "/users", {}), ("PUT", "/users/1", {}), ("PUT", "/users/1/password", {}),
               ("POST", "/users/1/unlock", None), ("DELETE", "/users/1", None)]


@pytest.mark.parametrize("method,path,payload", USER_ROUTES)
def test_role_user_gets_403_on_every_users_route(client, db, method, path, payload):
    make_user(db, "anna")
    c = logged_in_client("anna", USER_PASSWORD)
    r = c.request(method, path, json=payload)
    assert r.status_code == 403 and r.json() == NOT_ADMIN


@pytest.mark.parametrize("method,path,payload", USER_ROUTES)
def test_nobody_logged_in_gets_401(client, method, path, payload):
    assert anon_client().request(method, path, json=payload).status_code == 401


def test_changes_are_logged_at_info_without_secrets(admin, db, caplog):
    caplog.set_level(logging.INFO)
    r = admin.post("/users", json=body())
    uid = r.json()["id"]
    admin.put(f"/users/{uid}", json={"role": "admin"})
    admin.put(f"/users/{uid}", json={"is_active": False})
    admin.put(f"/users/{uid}/password", json={"password": NEW_PW})
    admin.delete(f"/users/{uid}")
    text = caplog.text
    for event in ("user created", "role changed", "user disabled", "password reset", "user deleted"):
        assert event in text, event
    assert NEW_PW not in text and "scrypt$" not in text and "boss" in text


def test_no_hash_or_password_in_any_users_response(admin, db):
    make_user(db, "anna")
    texts = [admin.get("/users").text, admin.post("/users", json=body(name="zed")).text, admin.post("/users", json=body(name="zed")).text,
             admin.post("/users", json=body(name="q", password="x")).text]
    blob = "\n".join(texts)
    assert NEW_PW not in blob and "scrypt$" not in blob and not re.search(r'"(password|password_hash|token)"', blob)
