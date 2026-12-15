"""0.8.0 B4: the single pure-ASGI auth middleware (cookie first, silent emergency Basic, CSRF before credentials)."""
import asyncio
import logging
import threading

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import auth, sessions
from app.main import app
from auth_helpers import anon_client, make_user
from conftest import TEST_PASSWORD, TEST_USERNAME, basic_header

GOOD = basic_header(TEST_USERNAME, TEST_PASSWORD)
UNAUTH = {"detail": "Treba sa prihlásiť."}
EXEMPT_ROUTES = [("GET", "/health"), ("GET", "/meta"), ("GET", "/ui"), ("GET", "/"),
                 ("POST", "/auth/login"), ("POST", "/auth/logout"), ("GET", "/auth/session")]


@pytest.fixture(autouse=True)
def _no_failure_delay(monkeypatch):
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 0)


def mini_app(factory=None):
    """A tiny app behind the real middleware with every exempt path, one protected path and a who-am-i route."""
    mini = FastAPI()

    @mini.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "DELETE"])
    async def echo(request: Request, path: str):
        ctx = request.scope.get("auth")
        return {"path": path, "user": request.scope.get("auth_user"), "role": getattr(ctx, "role", None),
                "emergency": getattr(ctx, "emergency", None), "thread": threading.get_ident()}

    mini.add_middleware(auth.BasicAuthMiddleware)
    if factory is not None:
        mini.state.session_factory = factory
    return TestClient(mini, headers={})


def cookie(token):
    return {"Cookie": f"kj_session={token}"}


def sleeps(monkeypatch):
    calls = []

    async def rec(seconds):
        calls.append(seconds)

    monkeypatch.setattr(auth.asyncio, "sleep", rec)
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 1.0)
    return calls


# ---- no challenge, the two 401 flavours -----------------------------------------------------------------------

def test_nothing_sent_is_401_json_without_delay_and_without_challenge(client, monkeypatch):
    calls = sleeps(monkeypatch)
    r = anon_client().get("/trips")
    assert r.status_code == 401 and r.json() == UNAUTH and "www-authenticate" not in r.headers
    assert calls == []


def test_stale_cookie_alone_counts_as_nothing_sent(client, monkeypatch):
    calls = sleeps(monkeypatch)
    r = anon_client().get("/trips", headers=cookie("stale-token-that-does-not-exist"))
    assert r.status_code == 401 and r.json() == UNAUTH and calls == []


@pytest.mark.parametrize("header", [basic_header(TEST_USERNAME, "zle-heslo-123456"), {"Authorization": "Bearer abc"}, {"Authorization": "Basic !!!"},
                                    basic_header("kto-si", TEST_PASSWORD)])
def test_wrong_credentials_get_the_delay_and_no_challenge(client, monkeypatch, header):
    calls = sleeps(monkeypatch)
    r = anon_client().get("/trips", headers=header)
    assert r.status_code == 401 and r.json() == UNAUTH and "www-authenticate" not in r.headers
    assert calls == [1.0]


def test_no_response_ever_carries_www_authenticate(client):
    c = anon_client()
    for path in ("/trips", "/ui", "/settings", "/nope", "/docs"):
        for h in ({}, GOOD, basic_header("a", "b")):
            assert "www-authenticate" not in c.get(path, headers=h).headers


# ---- cookie sessions -------------------------------------------------------------------------------------------

def test_valid_cookie_opens_the_app(client, db):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    r = anon_client().get("/trips", headers=cookie(token))
    assert r.status_code == 200


def test_cookie_wins_over_a_bad_basic_header_and_no_delay(client, db, monkeypatch):
    calls = sleeps(monkeypatch)
    token = sessions.create_session(db, make_user(db).id)
    r = anon_client().get("/trips", headers={**cookie(token), **basic_header("zly", "zle-heslo-123456")})
    assert r.status_code == 200 and calls == []


def test_cookie_wins_over_valid_emergency_basic(db, session_factory):
    u = make_user(db, "anna", "user")
    token = sessions.create_session(db, u.id)
    c = mini_app(session_factory)
    r = c.get("/who", headers={**cookie(token), **GOOD})
    assert r.json()["user"] == "anna" and r.json()["role"] == "user" and r.json()["emergency"] is False


def test_basic_is_used_only_without_a_valid_cookie(db, session_factory):
    c = mini_app(session_factory)
    r = c.get("/who", headers={**cookie("stale"), **GOOD})
    assert r.status_code == 200 and r.json()["user"] == TEST_USERNAME and r.json()["role"] == "admin" and r.json()["emergency"] is True


def test_web_users_cannot_use_basic(client, db):
    make_user(db, "anna")
    from auth_helpers import USER_PASSWORD

    assert anon_client().get("/trips", headers=basic_header("anna", USER_PASSWORD)).status_code == 401


def test_emergency_basic_never_touches_the_database():
    def exploding():
        raise AssertionError("the database must not be touched")

    c = mini_app(exploding)
    assert c.get("/who", headers=GOOD).status_code == 200
    assert c.get("/who").status_code == 401  # nothing sent: no lookup either
    assert c.get("/who", headers=basic_header("x", "y")).status_code == 401


def _broken_factory():
    raise OperationalError("select", {}, Exception("db down"))


def test_database_error_during_lookup_is_503_never_access():
    c = mini_app(_broken_factory)
    r = c.get("/who", headers=cookie("some-token"))
    assert r.status_code == 503 and r.json() == {"detail": "Server je dočasne nedostupný, skús to znova."}
    assert "www-authenticate" not in r.headers


def test_database_error_still_lets_emergency_basic_through_and_wrong_basic_gets_503():
    c = mini_app(_broken_factory)
    assert c.get("/who", headers={**cookie("some-token"), **GOOD}).status_code == 200
    assert c.get("/who", headers={**cookie("some-token"), **basic_header("a", "b")}).status_code == 503


def test_missing_session_factory_fails_loudly_not_as_503():
    c = mini_app(None)
    with pytest.raises(AttributeError):
        c.get("/who", headers=cookie("some-token"))


def test_lookup_runs_in_a_worker_thread_and_db_session_is_closed_before_the_app(db, session_factory):
    token = sessions.create_session(db, make_user(db).id)
    opened, in_factory_threads = [], []

    def factory():
        in_factory_threads.append(threading.get_ident())
        s = session_factory()
        opened.append(s)
        return s

    mini = FastAPI()
    seen = {}

    @mini.get("/who")
    async def who():
        seen["open_at_app"] = [s.in_transaction() for s in opened]
        seen["loop_thread"] = threading.get_ident()
        return {}

    mini.add_middleware(auth.BasicAuthMiddleware)
    mini.state.session_factory = factory
    assert TestClient(mini, headers={}).get("/who", headers=cookie(token)).status_code == 200
    assert opened and seen["open_at_app"] == [False] * len(opened)
    assert in_factory_threads[0] != seen["loop_thread"]


# ---- must change password ---------------------------------------------------------------------------------------

def test_must_change_password_session_may_only_use_auth_routes(db, session_factory):
    u = make_user(db, "anna", must_change=True)
    token = sessions.create_session(db, u.id)
    c = mini_app(session_factory)
    r = c.get("/trips", headers=cookie(token))
    assert r.status_code == 403 and r.json() == {"detail": "Najprv si zmeň heslo."}
    assert c.post("/users", headers=cookie(token)).status_code == 403
    assert c.post("/auth/password", headers=cookie(token)).status_code == 200  # reaches the route
    assert c.get("/health").status_code == 200


# ---- exempt set -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method,path", EXEMPT_ROUTES)
def test_exempt_paths_pass_without_credentials(method, path):
    assert mini_app().request(method, path).status_code == 200


@pytest.mark.parametrize("method,path", [("HEAD", "/health"), ("HEAD", "/meta"), ("HEAD", "/ui"), ("HEAD", "/"), ("GET", "/ui?x=1"), ("HEAD", "/ui?x=1")])
def test_exempt_head_and_ui_query(method, path):
    assert mini_app().request(method, path).status_code == 200


@pytest.mark.parametrize("method,url", [
    ("GET", "/health?x=1"), ("GET", "/meta?x=1"), ("GET", "/health/"), ("GET", "/uix"), ("GET", "/UI"), ("POST", "/ui"),
    ("POST", "/health"), ("GET", "/auth/login"), ("POST", "/auth/session"), ("GET", "/auth/logout"), ("GET", "/assets/x.png"),
    ("GET", "/auth/session/"), ("GET", "/auth/password"), ("POST", "/auth/password"), ("GET", "/users"),
])
def test_everything_else_needs_login(method, url):
    r = mini_app().request(method, url)
    assert r.status_code == 401, (method, url)


@pytest.mark.parametrize("method,path", EXEMPT_ROUTES)
def test_stale_basic_header_never_blocks_exempt_paths(method, path, monkeypatch):
    calls = sleeps(monkeypatch)
    c = mini_app()
    assert c.request(method, path, headers=basic_header("stary", "stare-heslo-123456")).status_code == 200
    assert c.request(method, path, headers={**basic_header("stary", "x"), **cookie("stale")}).status_code == 200
    assert calls == []


# ---- CSRF before credentials ------------------------------------------------------------------------------------

@pytest.mark.parametrize("headers", [{"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "http://evil.example"}, {"Origin": "null"}])
@pytest.mark.parametrize("path", ["/trips", "/auth/login", "/auth/logout", "/drivers"])
def test_cross_site_unsafe_requests_are_403_before_credentials(monkeypatch, headers, path):
    calls = sleeps(monkeypatch)
    c = mini_app()
    for creds in ({}, GOOD, basic_header("zly", "zle-heslo-123456")):
        r = c.post(path, headers={**headers, **creds})
        assert r.status_code == 403 and r.json() == {"detail": "Požiadavka z inej stránky sa nepovolila."}
    assert calls == []  # no delay, so a cross-site page cannot burn the failure budget either


def test_cross_site_get_is_not_blocked():
    assert mini_app().get("/health", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200


@pytest.mark.parametrize(
    "origin,host,public,blocked",
    [
        ("https://knihajazd.lan", "knihajazd.lan", "https://knihajazd.lan", False),
        ("http://knihajazd.lan", "knihajazd.lan", "https://knihajazd.lan", True),  # http and https of one name differ
        ("https://knihajazd.lan:8443", "knihajazd.lan", "https://knihajazd.lan", True),
        ("http://192.168.1.5:8014", "192.168.1.5:8014", "https://knihajazd.lan", False),  # other host: host-based rule
        ("http://192.168.1.5:8014", "192.168.1.5:9", "https://knihajazd.lan", True),
        ("HTTPS://KnihaJazd.LAN", "KNIHAJAZD.lan", "https://knihajazd.lan", False),
        ("http://testserver", "testserver", "", False),
        ("null", "knihajazd.lan", "https://knihajazd.lan", True),
    ],
)
def test_origin_fallback_host_based_and_full_origin_for_the_public_host(origin, host, public, blocked):
    scope = {"method": "POST", "headers": [(b"origin", origin.encode()), (b"host", host.encode())]}
    assert auth.BasicAuthMiddleware._is_cross_site(scope, public_origin=public) is blocked


def test_sec_fetch_site_still_decides_alone_even_with_a_public_origin():
    scope = {"method": "POST", "headers": [(b"sec-fetch-site", b"same-origin"), (b"origin", b"http://elsewhere"), (b"host", b"knihajazd.lan")]}
    assert auth.BasicAuthMiddleware._is_cross_site(scope, public_origin="https://knihajazd.lan") is False


# ---- global budget for failed Basic -----------------------------------------------------------------------------

def test_failed_basic_budget_gives_429_without_sleep_and_a_correct_password_still_passes(monkeypatch):
    calls = sleeps(monkeypatch)
    now = [100.0]
    monkeypatch.setattr(auth, "monotonic", lambda: now[0])
    c = mini_app()
    bad = basic_header("zly", "zle-heslo-123456")
    # round 1 (R2): the budget is now 1 per second sustained (was 5 per second); same guarantees, tighter number
    assert c.get("/who", headers=bad).status_code == 401
    assert calls == [1.0]
    r = c.get("/who", headers=bad)
    assert r.status_code == 429 and r.headers["retry-after"] == "1" and calls == [1.0]  # no sleep
    assert "detail" in r.json() and "www-authenticate" not in r.headers
    assert c.get("/who", headers=GOOD).status_code == 200  # never locks the account
    now[0] += 1.01
    assert c.get("/who", headers=bad).status_code == 401  # the window moved on


def test_requests_with_nothing_sent_do_not_spend_the_budget(monkeypatch):
    monkeypatch.setattr(auth, "monotonic", lambda: 5.0)
    c = mini_app()
    for _ in range(20):
        assert c.get("/who").status_code == 401
    assert c.get("/who", headers=basic_header("zly", "zle-heslo-123456")).status_code == 401


# ---- misc -------------------------------------------------------------------------------------------------------

def test_websocket_is_denied_even_with_right_credentials():
    from starlette.websockets import WebSocketDisconnect

    c = mini_app()
    for headers in ({}, GOOD):
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/ws", headers=headers):
                pass


def test_scope_carries_the_user_name(db, session_factory):
    token = sessions.create_session(db, make_user(db, "anna").id)
    c = mini_app(session_factory)
    assert c.get("/who", headers=cookie(token)).json()["user"] == "anna"
    assert c.get("/who", headers=GOOD).json()["user"] == TEST_USERNAME


def test_emergency_basic_use_is_logged_at_info_without_secrets(caplog):
    caplog.set_level(logging.INFO)
    mini_app().get("/who", headers=GOOD)
    text = caplog.text
    assert "emergency" in text.lower() and TEST_PASSWORD not in text and GOOD["Authorization"].split()[1] not in text


def test_wrong_basic_is_logged_without_the_submitted_values(caplog):
    caplog.set_level(logging.DEBUG)
    mini_app().get("/who", headers=basic_header("tajne-meno-xyz", "tajne-heslo-xyz-123"))
    assert "tajne" not in caplog.text


def test_middleware_class_is_pure_asgi_and_the_only_one():
    from starlette.middleware.base import BaseHTTPMiddleware

    assert not issubclass(auth.BasicAuthMiddleware, BaseHTTPMiddleware)
    # round 2 B4 added the small pure-ASGI NoStoreMiddleware (Cache-Control: no-store); the login middleware is the only other one
    assert not issubclass(auth.NoStoreMiddleware, BaseHTTPMiddleware)
    assert [m.cls for m in app.user_middleware] == [auth.NoStoreMiddleware, auth.BasicAuthMiddleware]


# ---- cookie flags -----------------------------------------------------------------------------------------------

def _scope(host="testserver", scheme="http"):
    return {"scheme": scheme, "headers": [(b"host", host.encode())]}


def test_cookie_flags_without_public_origin():
    c = auth.build_session_cookie("TOKEN", _scope(), public_origin="")
    assert c.startswith("kj_session=TOKEN;")
    for part in ("HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=2592000"):
        assert part in c
    assert "Secure" not in c and "Domain" not in c


def test_secure_when_the_app_sees_https():
    assert "Secure" in auth.build_session_cookie("T", _scope(scheme="https"), public_origin="")


def test_secure_with_https_public_origin_only_for_its_host():
    assert "Secure" in auth.build_session_cookie("T", _scope("knihajazd.lan"), public_origin="https://knihajazd.lan")
    assert "Secure" in auth.build_session_cookie("T", _scope("KnihaJazd.LAN"), public_origin="https://knihajazd.lan")
    assert "Secure" not in auth.build_session_cookie("T", _scope("192.168.1.5:8014"), public_origin="https://knihajazd.lan")
    assert "Secure" not in auth.build_session_cookie("T", _scope("knihajazd.lan"), public_origin="http://knihajazd.lan")


def test_delete_cookie_has_identical_attributes_and_max_age_zero():
    for scope, origin in ((_scope(), ""), (_scope("knihajazd.lan"), "https://knihajazd.lan")):
        make, kill = auth.build_session_cookie("T", scope, public_origin=origin), auth.build_delete_cookie(scope, public_origin=origin)
        attrs = lambda c: {p.strip().split("=")[0] for p in c.split(";")[1:]} - {"Max-Age", "Expires"}
        assert attrs(make) == attrs(kill) and "Max-Age=0" in kill and kill.startswith("kj_session=;")


@pytest.mark.parametrize("path", ["//health", "//ui", "/health//", "/./health", "/%2Fhealth", "/ui%2F"])
def test_odd_raw_paths_are_not_exempt(path):
    # httpx rewrites "//x" to a host, so check the predicate on a raw scope
    scope = {"method": "GET", "path": path, "query_string": b"", "headers": []}
    assert auth.BasicAuthMiddleware._is_exempt(scope) is False


def test_emergency_basic_compares_name_and_password_with_compare_digest_always_both(monkeypatch):
    seen = []
    real = auth.secrets.compare_digest
    monkeypatch.setattr(auth.secrets, "compare_digest", lambda a, b: seen.append((a, b)) or real(a, b))
    c = mini_app()
    for header in (GOOD, basic_header("zly", TEST_PASSWORD), basic_header(TEST_USERNAME, "zle-heslo-123456"), {"Authorization": "Basic"}):
        seen.clear()
        c.get("/who", headers=header)
        assert len(seen) == 2, header  # both parts, no early exit, never ==
