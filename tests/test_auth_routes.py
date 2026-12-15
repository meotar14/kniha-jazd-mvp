"""0.8.0 B5: /auth/login, /auth/logout, /auth/session, /auth/password. Invented accounts only."""
import logging

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app import auth, auth_routes, models, passwords, sessions
from auth_helpers import ADMIN_PASSWORD, USER_PASSWORD, anon_client, login, make_user
from conftest import TEST_PASSWORD, TEST_USERNAME

GENERIC = {"detail": "Meno alebo heslo nie je správne."}
BAD_BODY = {"detail": "Zadaj meno a heslo."}


@pytest.fixture(autouse=True)
def _fast(fast_hashing, monkeypatch):
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 0)


@pytest.fixture
def clockless(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(auth_routes, "monotonic", lambda: now[0])
    monkeypatch.setattr(auth, "monotonic", lambda: now[0])
    return now


def _broken():
    raise OperationalError("select", {}, Exception("db down"))


@pytest.fixture
def broken_db(client):
    from app.main import app

    previous = app.state.session_factory
    app.state.session_factory = _broken
    yield
    app.state.session_factory = previous


def count_scrypt(monkeypatch):
    calls = []
    real = passwords._scrypt
    monkeypatch.setattr(passwords, "_scrypt", lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


def token_of(response):
    cookie = response.headers["set-cookie"]
    return cookie.split(";")[0].split("=", 1)[1]


# ---- login ------------------------------------------------------------------------------------------------------

def test_login_ok_returns_the_contract_body_and_a_working_cookie(client, db):
    make_user(db, "anna", "user", display_name="Anna Nováková")
    c = anon_client()
    r = login(c, "anna", USER_PASSWORD)
    assert r.status_code == 200
    assert r.json() == {"name": "anna", "display_name": "Anna Nováková", "role": "user", "emergency": False, "must_change_password": False, "features": {"scan": False}}
    cookie = r.headers["set-cookie"]
    for part in ("kj_session=", "HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=2592000"):
        assert part in cookie
    assert "Domain" not in cookie and "Secure" not in cookie
    assert c.get("/trips").status_code == 200  # the client keeps the cookie
    db.expire_all()
    assert db.execute(select(models.User)).scalar_one().last_login_at is not None


def test_login_name_is_case_insensitive_for_web_users(client, db):
    make_user(db, "Anna")
    assert login(anon_client(), "ANNA", USER_PASSWORD).status_code == 200
    assert login(anon_client(), " anna ", USER_PASSWORD).status_code == 200


def test_every_login_gets_a_fresh_token(client, db):
    make_user(db, "anna")
    t1, t2 = token_of(login(anon_client(), "anna", USER_PASSWORD)), token_of(login(anon_client(), "anna", USER_PASSWORD))
    assert t1 != t2
    db.expire_all()
    assert len(db.execute(select(models.AuthSession)).scalars().all()) == 2


def test_must_change_password_is_reported_and_gates_the_app(client, db):
    make_user(db, "anna", must_change=True)
    c = anon_client()
    r = login(c, "anna", USER_PASSWORD)
    assert r.json()["must_change_password"] is True
    assert c.get("/trips").status_code == 403
    assert c.get("/auth/session").json()["must_change_password"] is True


def test_emergency_account_logs_in_through_the_same_route(client, db, monkeypatch):
    calls = count_scrypt(monkeypatch)
    c = anon_client()
    r = login(c, TEST_USERNAME, TEST_PASSWORD)
    assert r.status_code == 200
    assert r.json() == {"name": TEST_USERNAME, "display_name": TEST_USERNAME, "role": "admin", "emergency": True, "must_change_password": False, "features": {"scan": False}}
    assert calls == []  # the emergency account never hashes
    assert c.get("/trips").status_code == 200
    db.expire_all()
    assert db.execute(select(models.AuthSession)).scalar_one().user_id is None


@pytest.mark.parametrize("who", ["wrong_password", "unknown_name", "disabled_user", "emergency_wrong"])
def test_failed_logins_are_identical_and_cost_exactly_one_scrypt(client, db, monkeypatch, who):
    make_user(db, "anna")
    make_user(db, "off", active=False)
    calls = count_scrypt(monkeypatch)
    name, pw = {"wrong_password": ("anna", "ine-heslo-1234567"), "unknown_name": ("nikto", USER_PASSWORD),
                "disabled_user": ("off", USER_PASSWORD), "emergency_wrong": (TEST_USERNAME, "ine-heslo-1234567")}[who]
    r = login(anon_client(), name, pw)
    assert r.status_code == 401 and r.json() == GENERIC
    assert "set-cookie" not in r.headers and "www-authenticate" not in r.headers
    assert len(calls) == 1


def test_correct_user_login_costs_one_scrypt_too(client, db, monkeypatch):
    make_user(db, "anna")
    calls = count_scrypt(monkeypatch)
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 200
    assert len(calls) == 1


def test_failed_login_waits_one_second_and_success_does_not(client, db, monkeypatch):
    make_user(db, "anna")
    waits = []

    async def rec(seconds):
        waits.append(seconds)

    monkeypatch.setattr(auth.asyncio, "sleep", rec)
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 1.0)
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 200 and waits == []
    assert login(anon_client(), "anna", "ine-heslo-1234567").status_code == 401 and waits == [1.0]


@pytest.mark.parametrize(
    "kwargs",
    [dict(content=b"not json"), dict(content=b"[]"), dict(content=b"null"), dict(json={}), dict(json={"name": "a"}), dict(json={"password": "x"}),
     dict(json={"name": 1, "password": "x"}), dict(json={"name": "a", "password": None}), dict(json={"name": "", "password": ""}),
     dict(json={"name": "   ", "password": "x"}), dict(json={"name": "a", "password": "x" * 5000}), dict(content=b"")],
)
def test_bad_bodies_are_400_and_never_echo(client, kwargs, caplog):
    caplog.set_level(logging.DEBUG)
    kwargs = dict(kwargs)
    headers = {"content-type": "application/json"} if "content" in kwargs else {}
    r = anon_client().post("/auth/login", headers=headers, **kwargs)
    assert r.status_code == 400 and r.json() == BAD_BODY
    assert "xxxxx" not in r.text and "xxxxx" not in caplog.text


def test_oversized_body_is_refused_before_it_is_parsed(client):
    big = b'{"name": "a", "password": "' + b"y" * 20000 + b'"}'
    r = anon_client().post("/auth/login", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json() == BAD_BODY


def test_422_style_problems_never_return_input(client):
    r = anon_client().post("/auth/login", json={"name": ["x"], "password": {"secret": "tajne-heslo-xyz"}})
    assert r.status_code == 400 and "tajne" not in r.text


def test_login_accepts_form_posts_as_bad_body(client):
    r = anon_client().post("/auth/login", data={"name": "anna", "password": "x"})
    assert r.status_code == 400


# ---- name wait ---------------------------------------------------------------------------------------------------

def _fail(c, name, n, pw="ine-heslo-1234567"):
    return [login(c, name, pw).status_code for _ in range(n)]


def test_ten_failures_lock_the_name_for_a_flat_60_seconds(client, db, clockless):
    make_user(db, "anna")
    c = anon_client()
    for _ in range(10):
        clockless[0] += 1.5  # keep the global budget out of the picture
        assert login(c, "anna", "ine-heslo-1234567").status_code == 401
    r = login(c, "anna", "ine-heslo-1234567")
    assert r.status_code == 429 and r.headers["retry-after"] == "60"
    assert r.json() == {"detail": "Prihlásenie je dočasne zamknuté, skús o 60 s.", "retry_after": 60}
    clockless[0] += 20.4
    r = login(c, "anna", USER_PASSWORD)  # the CORRECT password is refused during the wait, too
    assert r.status_code == 429 and r.headers["retry-after"] == "40" and "set-cookie" not in r.headers
    clockless[0] += 40
    assert login(c, "anna", USER_PASSWORD).status_code == 200


def test_unknown_and_known_names_take_the_same_path_and_give_the_same_answers(client, db, clockless):
    make_user(db, "anna")
    answers = {}
    for name in ("anna", "nikto"):
        c = anon_client()
        out = []
        for _ in range(11):
            clockless[0] += 1.5
            r = login(c, name, "ine-heslo-1234567")
            out.append((r.status_code, r.json(), r.headers.get("retry-after")))
        answers[name] = out
    assert answers["anna"] == answers["nikto"] and answers["anna"][-1][0] == 429


def test_the_wait_is_per_name_and_a_success_resets_the_count(client, db, clockless):
    make_user(db, "anna")
    make_user(db, "boris")
    c = anon_client()
    for _ in range(9):
        clockless[0] += 1.5
        login(c, "anna", "ine-heslo-1234567")
    assert login(c, "boris", USER_PASSWORD).status_code == 200  # other names are untouched
    assert login(c, "anna", USER_PASSWORD).status_code == 200  # 9 failures, then a success: count cleared
    for _ in range(9):
        clockless[0] += 1.5
        assert login(c, "anna", "ine-heslo-1234567").status_code == 401
    assert login(c, "anna", USER_PASSWORD).status_code == 200


def test_old_failures_decay(client, db, clockless):
    make_user(db, "anna")
    c = anon_client()
    for _ in range(9):
        clockless[0] += 1.5
        login(c, "anna", "ine-heslo-1234567")
    clockless[0] += 3600
    clockless[0] += 1.5
    assert login(c, "anna", "ine-heslo-1234567").status_code == 401  # would have been the 10th
    assert login(c, "anna", USER_PASSWORD).status_code == 200


def test_emergency_account_is_never_locked(client, db, clockless):
    c = anon_client()
    for _ in range(25):
        clockless[0] += 1.5
        assert login(c, TEST_USERNAME, "ine-heslo-1234567").status_code == 401
    assert login(c, TEST_USERNAME, TEST_PASSWORD).status_code == 200


def test_emergency_login_failures_spend_the_global_budget_but_a_correct_password_passes(client, db, clockless):
    c = anon_client()
    # round 1 (R2): 1 failure per second sustained (was 5 per second)
    codes = [login(c, TEST_USERNAME, "ine-heslo-1234567").status_code for _ in range(4)]
    assert codes == [401, 429, 429, 429]
    assert login(c, TEST_USERNAME, TEST_PASSWORD).status_code == 200


def test_wait_map_is_bounded(client, clockless):
    c = anon_client()
    for i in range(auth_routes.MAX_TRACKED_NAMES + 300):
        clockless[0] += 1.5
        login(c, f"nobody{i}", "ine-heslo-1234567")
    assert len(auth_routes.throttle) <= auth_routes.MAX_TRACKED_NAMES


def test_admission_queue_full_is_429_not_500(client, db, monkeypatch):
    make_user(db, "anna")

    async def busy(fn, *args):
        raise passwords.HashBusy("full")

    monkeypatch.setattr(passwords.limiter, "run", busy)
    r = login(anon_client(), "anna", USER_PASSWORD)
    assert r.status_code == 429 and "retry-after" in r.headers and r.json()["retry_after"] >= 1


def test_database_error_is_503_never_a_login(broken_db):
    r = login(anon_client(), "anna", USER_PASSWORD)
    assert r.status_code == 503 and r.json() == {"detail": "Server je dočasne nedostupný, skús to znova."}
    r = login(anon_client(), TEST_USERNAME, TEST_PASSWORD)  # the emergency account needs the database for its session
    assert r.status_code == 503


def test_cross_site_login_is_403_before_credentials(client, db):
    make_user(db, "anna")
    for h in ({"Sec-Fetch-Site": "cross-site"}, {"Origin": "http://evil.example"}, {"Origin": "null"}):
        r = login(anon_client(), "anna", USER_PASSWORD, **h)
        assert r.status_code == 403 and "set-cookie" not in r.headers


def test_stale_basic_header_does_not_block_login(client, db):
    from conftest import basic_header

    make_user(db, "anna")
    assert login(anon_client(), "anna", USER_PASSWORD, **basic_header("stary", "stare-heslo-123456")).status_code == 200


def test_no_secret_in_any_login_response_or_log(client, db, caplog):
    caplog.set_level(logging.DEBUG)
    make_user(db, "anna")
    texts = []
    for name, pw in (("anna", USER_PASSWORD), ("anna", "ine-tajne-heslo-777"), ("nikto-xyz", "ine-tajne-heslo-888"), (TEST_USERNAME, TEST_PASSWORD), (TEST_USERNAME, "ine-tajne-heslo-999")):
        r = login(anon_client(), name, pw)
        texts.append(r.text + str(dict(r.headers)).replace(r.headers.get("set-cookie", "\0"), ""))
    texts.append(caplog.text)
    blob = "\n".join(texts)
    for secret in (USER_PASSWORD, TEST_PASSWORD, "ine-tajne-heslo-777", "ine-tajne-heslo-888", "ine-tajne-heslo-999", "nikto-xyz", "scrypt$"):
        assert secret not in blob, secret


def test_login_events_are_logged_at_info_with_real_names_only(client, db, caplog):
    caplog.set_level(logging.INFO)
    make_user(db, "anna")
    login(anon_client(), "anna", USER_PASSWORD)
    login(anon_client(), "anna", "ine-heslo-1234567")
    login(anon_client(), "nikto-xyz", "ine-heslo-1234567")
    text = caplog.text
    assert "login ok" in text and "login failed" in text and "anna" in text and "nikto-xyz" not in text


# ---- session -----------------------------------------------------------------------------------------------------

def test_session_reports_the_cookie_session_only(client, db, monkeypatch):
    make_user(db, "anna", "admin", password=ADMIN_PASSWORD, display_name="Anna")
    c = anon_client()
    waits = []

    async def rec(seconds):
        waits.append(seconds)

    monkeypatch.setattr(auth.asyncio, "sleep", rec)
    r = c.get("/auth/session")
    assert r.status_code == 401 and r.json() == {"detail": "Treba sa prihlásiť."} and waits == []
    from conftest import TEST_AUTH_HEADERS

    assert c.get("/auth/session", headers=TEST_AUTH_HEADERS).status_code == 401  # cached Basic does not count
    login(c, "anna", ADMIN_PASSWORD)
    r = c.get("/auth/session")
    assert r.status_code == 200
    assert r.json() == {"name": "anna", "display_name": "Anna", "role": "admin", "emergency": False, "must_change_password": False, "features": {"scan": False}}


def test_session_after_expiry_and_for_a_disabled_user(client, db, monkeypatch):
    u = make_user(db, "anna")
    c = anon_client()
    login(c, "anna", USER_PASSWORD)
    u.is_active = False
    db.commit()
    assert c.get("/auth/session").status_code == 401
    u.is_active = True
    db.commit()
    assert c.get("/auth/session").status_code == 200
    from datetime import timedelta

    real = sessions.now
    monkeypatch.setattr(sessions, "now", lambda: real() + timedelta(days=31))
    assert c.get("/auth/session").status_code == 401


def test_session_503_on_database_error(broken_db):
    c = anon_client()
    r = c.get("/auth/session", headers={"Cookie": "kj_session=abc"})
    assert r.status_code == 503


# ---- logout ------------------------------------------------------------------------------------------------------

def test_logout_deletes_the_row_and_the_cookie(client, db):
    make_user(db, "anna")
    c = anon_client()
    login(c, "anna", USER_PASSWORD)
    r = c.post("/auth/logout")
    assert r.status_code == 204 and r.content == b""
    cookie = r.headers["set-cookie"]
    assert "kj_session=" in cookie and "Max-Age=0" in cookie and "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Path=/" in cookie
    db.expire_all()
    assert db.execute(select(models.AuthSession)).first() is None
    assert c.get("/trips").status_code == 401


def test_logout_works_without_a_session_and_with_garbage(client):
    c = anon_client()
    assert c.post("/auth/logout").status_code == 204
    r = c.post("/auth/logout", headers={"Cookie": "kj_session=garbage"})
    assert r.status_code == 204 and "Max-Age=0" in r.headers["set-cookie"]


def test_logout_only_ends_its_own_session(client, db):
    make_user(db, "anna")
    a, b = anon_client(), anon_client()
    login(a, "anna", USER_PASSWORD)
    login(b, "anna", USER_PASSWORD)
    a.post("/auth/logout")
    assert b.get("/trips").status_code == 200


# ---- password ----------------------------------------------------------------------------------------------------

NEW = "Nove-Heslo-Pouzivatela-1"


def test_password_change_kills_other_sessions_keeps_this_one_and_clears_must_change(client, db):
    make_user(db, "anna", must_change=True)
    a, other = anon_client(), anon_client()
    login(a, "anna", USER_PASSWORD)
    login(other, "anna", USER_PASSWORD)
    r = a.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": NEW})
    assert r.status_code == 204
    assert a.get("/trips").status_code == 200  # current session stays and the gate is gone
    assert other.get("/auth/session").status_code == 401
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 401
    assert login(anon_client(), "anna", NEW).status_code == 200
    db.expire_all()
    assert db.execute(select(models.User)).scalar_one().must_change_password is False


@pytest.mark.parametrize(
    "current,new,message",
    [
        ("falosne-heslo-12345", NEW, "Súčasné heslo nie je správne."),
        (USER_PASSWORD, "kratke-heslo-1", "Nové heslo musí mať aspoň 15 znakov."),
        (USER_PASSWORD, USER_PASSWORD, "Nové heslo musí byť iné ako súčasné."),
    ],
)
def test_password_change_errors(client, db, current, new, message):
    make_user(db, "anna")
    c = anon_client()
    login(c, "anna", USER_PASSWORD)
    r = c.post("/auth/password", json={"current_password": current, "new_password": new})
    assert r.status_code == 400 and r.json() == {"detail": message}
    assert new not in r.text and current not in r.text
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 200


def test_password_change_bad_bodies_and_too_long(client, db):
    make_user(db, "anna")
    c = anon_client()
    login(c, "anna", USER_PASSWORD)
    for kw in (dict(json={}), dict(json={"current_password": 1, "new_password": 2}), dict(content=b"x", headers={"content-type": "application/json"})):
        r = c.post("/auth/password", **kw)
        assert r.status_code == 400 and "detail" in r.json()
    r = c.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": "ž" * 600})
    assert r.status_code == 400


def test_emergency_account_cannot_change_its_password_here(client):
    c = anon_client()
    login(c, TEST_USERNAME, TEST_PASSWORD)
    r = c.post("/auth/password", json={"current_password": TEST_PASSWORD, "new_password": NEW})
    assert r.status_code == 403 and r.json() == {"detail": "Núdzový účet sa mení v nastaveniach servera."}
    from conftest import TEST_AUTH_HEADERS

    r = anon_client().post("/auth/password", json={"current_password": TEST_PASSWORD, "new_password": NEW}, headers=TEST_AUTH_HEADERS)
    assert r.status_code == 403  # Basic emergency too


def test_password_change_needs_a_login(client):
    assert anon_client().post("/auth/password", json={"current_password": "a", "new_password": "b"}).status_code == 401


def test_wrong_current_passwords_feed_the_same_name_wait(client, db, clockless):
    make_user(db, "anna")
    c = anon_client()
    login(c, "anna", USER_PASSWORD)
    for _ in range(10):
        clockless[0] += 1.5
        assert c.post("/auth/password", json={"current_password": "falosne-heslo-12345", "new_password": NEW}).status_code == 400
    r = c.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": NEW})
    assert r.status_code == 429 and "retry-after" in r.headers
    assert login(anon_client(), "anna", USER_PASSWORD).status_code == 429  # one wait per name


def test_password_change_is_logged_without_values(client, db, caplog):
    caplog.set_level(logging.INFO)
    make_user(db, "anna")
    c = anon_client()
    login(c, "anna", USER_PASSWORD)
    c.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": NEW})
    assert "password changed" in caplog.text and NEW not in caplog.text and USER_PASSWORD not in caplog.text


def test_emergency_login_compares_name_and_password_with_compare_digest(client, monkeypatch):
    seen = []
    real = auth_routes.secrets.compare_digest
    monkeypatch.setattr(auth_routes.secrets, "compare_digest", lambda a, b: seen.append((a, b)) or real(a, b))
    assert login(anon_client(), TEST_USERNAME, TEST_PASSWORD).status_code == 200
    assert (TEST_USERNAME.encode(), TEST_USERNAME.encode()) in seen and (TEST_PASSWORD.encode(), TEST_PASSWORD.encode()) in seen
