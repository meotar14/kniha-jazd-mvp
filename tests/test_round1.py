"""0.8.0 round 1 corrections after review (R1-R7)."""
import logging

import pytest
from fastapi.testclient import TestClient

from app import auth, auth_routes, passwords, sessions, users
from app.config import Settings, log_startup_warnings
from app.main import app
from auth_helpers import ADMIN_PASSWORD, USER_PASSWORD, anon_client, login, logged_in_client, make_user
from conftest import TEST_PASSWORD, TEST_USERNAME, basic_header
from test_auth_middleware import cookie, mini_app


@pytest.fixture(autouse=True)
def _fast(fast_hashing, monkeypatch):
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 0)


# ---- R1 /ui/ -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method", ["GET", "HEAD"])
@pytest.mark.parametrize("path", ["/ui/", "/ui/?x=1", "/ui"])
def test_ui_with_and_without_slash_is_exempt(method, path):
    assert mini_app().request(method, path).status_code == 200


def test_ui_slash_needs_no_credentials_but_other_methods_and_paths_still_do():
    c = mini_app()
    assert c.post("/ui/").status_code == 401
    for path in ("/ui//", "/ui/x", "/uix/"):
        assert c.get(path).status_code == 401, path


def test_ui_slash_route_is_served_when_the_route_exists():
    if not any(getattr(r, "path", None) == "/ui/" for r in app.routes):
        pytest.skip("the /ui/ route comes from the fixes-backend branch; after the merge this test must run")
    r = anon_client().get("/ui/")
    assert r.status_code == 200 and "<html" in r.text.lower()


# ---- R2 emergency budget -----------------------------------------------------------------------------------------

@pytest.fixture
def now(monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(auth, "monotonic", lambda: t[0])
    monkeypatch.setattr(auth_routes, "monotonic", lambda: t[0])
    return t


BAD = basic_header("zly", "zle-heslo-123456")
GOOD = basic_header(TEST_USERNAME, TEST_PASSWORD)


def test_budget_is_one_failure_per_second_sustained(client, now):
    c = mini_app()
    assert c.get("/who", headers=BAD).status_code == 401
    r = c.get("/who", headers=BAD)  # same second
    assert r.status_code == 429 and r.headers["retry-after"] == "1" and r.json()["retry_after"] == 1
    assert c.get("/who", headers=GOOD).status_code == 200  # a correct password always passes
    now[0] += 1.01
    assert c.get("/who", headers=BAD).status_code == 401


def test_budget_is_thirty_per_minute_and_retry_after_tells_when(client, now):
    c = mini_app()
    for _ in range(30):
        assert c.get("/who", headers=BAD).status_code == 401
        now[0] += 1.01
    r = c.get("/who", headers=BAD)
    assert r.status_code == 429 and 1 < int(r.headers["retry-after"]) <= 60
    assert r.json()["retry_after"] == int(r.headers["retry-after"])
    assert c.get("/who", headers=GOOD).status_code == 200
    now[0] += 60
    assert c.get("/who", headers=BAD).status_code == 401


def test_budget_refusal_does_not_sleep_and_does_not_extend_itself(client, now, monkeypatch):
    waits = []

    async def rec(s):
        waits.append(s)

    monkeypatch.setattr(auth.asyncio, "sleep", rec)
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 1.0)
    c = mini_app()
    c.get("/who", headers=BAD)
    for _ in range(50):
        assert c.get("/who", headers=BAD).status_code == 429
    assert waits == [1.0]
    now[0] += 1.01
    assert c.get("/who", headers=BAD).status_code == 401  # refusals were not counted as failures


def test_emergency_logins_and_basic_share_one_budget(client, now):
    c = anon_client()
    assert login(c, TEST_USERNAME, "ine-heslo-1234567").status_code == 401
    assert mini_app().get("/who", headers=BAD).status_code == 429
    r = login(c, TEST_USERNAME, "ine-heslo-1234567")
    assert r.status_code == 429 and "retry-after" in r.headers
    assert login(c, TEST_USERNAME, TEST_PASSWORD).status_code == 200


def test_startup_warning_says_name_is_discoverable_and_password_is_the_only_protection(caplog):
    s = Settings(app_username="anna", app_password="a" * 12)
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.auth"):
        log_startup_warnings(s)
    text = caplog.text.lower()
    assert "a" * 12 not in caplog.text
    assert "názov" in text or "meno" in text
    assert "jedin" in text and "ochran" in text  # the password is the only protection


def test_a_short_password_is_still_a_warning_not_an_error():
    Settings(app_username="anna", app_password="a" * 10)  # must not raise


# ---- R3 admin resets own password through /users -----------------------------------------------------------------

def test_admin_cannot_reset_their_own_password_through_users(client, db):
    me = make_user(db, "boss", "admin", password=ADMIN_PASSWORD)
    c = logged_in_client("boss", ADMIN_PASSWORD)
    r = c.put(f"/users/{me.id}/password", json={"password": "Nove-Heslo-Spravcu-1"})
    assert r.status_code == 400 and r.json() == {"detail": "Svoje heslo meň v časti Môj účet."}
    assert c.get("/trips").status_code == 200  # session untouched
    assert login(anon_client(), "boss", ADMIN_PASSWORD).status_code == 200
    other = make_user(db, "anna")
    assert c.put(f"/users/{other.id}/password", json={"password": "Nove-Heslo-Anny-1234"}).status_code == 204


# ---- R4 busy vs lock ---------------------------------------------------------------------------------------------

BUSY = {"detail": "Server je zaneprázdnený, skús to za chvíľu.", "retry_after": 2, "busy": True}


@pytest.fixture
def busy(monkeypatch):
    async def full(fn, *args):
        raise passwords.HashBusy("full")

    monkeypatch.setattr(passwords.limiter, "run", full)


def test_login_with_full_queue_says_busy_not_locked(client, db, busy):
    make_user(db, "anna")
    r = login(anon_client(), "anna", USER_PASSWORD)
    assert r.status_code == 429 and r.json() == BUSY and r.headers["retry-after"] == "2"
    r = login(anon_client(), TEST_USERNAME, "ine-heslo-1234567")
    assert r.status_code == 429 and r.json() == BUSY


def test_password_change_with_full_queue_says_busy(client, db, monkeypatch):
    make_user(db, "anna")
    c = logged_in_client("anna", USER_PASSWORD)

    async def full(fn, *args):
        raise passwords.HashBusy("full")

    monkeypatch.setattr(passwords.limiter, "run", full)
    r = c.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": "Nove-Heslo-Anny-1234"})
    assert r.status_code == 429 and r.json() == BUSY and r.headers["retry-after"] == "2"


def test_lock_reply_keeps_its_shape_without_busy(client, db, monkeypatch):
    make_user(db, "anna")
    t = [10.0]
    monkeypatch.setattr(auth_routes, "monotonic", lambda: t[0])
    c = anon_client()
    for _ in range(10):
        t[0] += 1.5
        login(c, "anna", "ine-heslo-1234567")
    r = login(c, "anna", USER_PASSWORD)
    assert r.status_code == 429 and "busy" not in r.json() and set(r.json()) == {"detail", "retry_after"}
    assert r.json()["detail"].startswith("Prihlásenie je dočasne zamknuté")


# ---- R5 username strip / collision warning -----------------------------------------------------------------------

def test_username_is_stripped_once_in_config():
    s = Settings(app_username="  anna  ", app_password="dlhe-heslo-123")
    assert s.app_username == "anna"


def test_username_from_file_is_stripped_too(tmp_path):
    f = tmp_path / "u"
    f.write_text(" anna \n")
    s = Settings(app_username="", app_password="dlhe-heslo-123", app_username_file=str(f))
    assert s.app_username == "anna"


def test_collision_warning_when_a_web_user_has_the_emergency_name(client, db, session_factory, caplog):
    make_user(db, TEST_USERNAME.upper())
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.auth"):
        users.warn_emergency_name_collision(session_factory)
    assert "núdzov" in caplog.text.lower() and TEST_USERNAME.upper() not in caplog.text


def test_no_collision_no_warning_and_db_errors_are_ignored(client, db, session_factory, caplog):
    make_user(db, "anna")
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.auth"):
        users.warn_emergency_name_collision(session_factory)

        def broken():
            raise RuntimeError("db down")

        users.warn_emergency_name_collision(broken)
    assert caplog.text == ""


# ---- R6 log path -------------------------------------------------------------------------------------------------

def test_emergency_basic_log_line_cannot_be_split_by_a_decoded_newline(caplog):
    caplog.set_level(logging.INFO)
    mini_app().get("/x%0aFAKE%20LOG%20LINE", headers=GOOD)
    lines = [l for l in caplog.text.splitlines() if "emergency account used HTTP Basic" in l]
    assert lines and not any(l.startswith("FAKE") for l in caplog.text.splitlines())
    assert "\n" not in lines[0]


# ---- R7 cookie + stale Basic on /auth/password -------------------------------------------------------------------

def test_auth_password_uses_the_cookie_when_a_stale_basic_header_is_present(client, db):
    make_user(db, "anna")
    c = logged_in_client("anna", USER_PASSWORD)
    r = c.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": "Nove-Heslo-Anny-1234"},
               headers=basic_header("stary", "stare-heslo-123456"))
    assert r.status_code == 204
    # and a valid emergency Basic next to the cookie does not turn the call into the emergency account
    r = c.post("/auth/password", json={"current_password": "Nove-Heslo-Anny-1234", "new_password": "Dalsie-Heslo-Anny-123"}, headers=GOOD)
    assert r.status_code == 204
