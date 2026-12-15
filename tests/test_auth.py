"""Login stream (0.7.0): one name and password from the environment, enforced by one pure ASGI middleware.
Invented credentials only (tests/conftest.py sets them before the app is imported)."""
import asyncio
import logging
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Mount

from app.main import app
from conftest import TEST_PASSWORD, TEST_USERNAME, basic_header
from helpers import backup_file

ROOT = Path(__file__).resolve().parent.parent
GOOD = basic_header(TEST_USERNAME, TEST_PASSWORD)
EXEMPT_STATUS = {  # exact answer without any login (0.8.0)
    ("GET", "/health"): 200, ("GET", "/meta"): 200, ("GET", "/ui"): 200, ("GET", "/ui/"): 200, ("GET", "/"): 302,
    ("HEAD", "/health"): 200, ("HEAD", "/meta"): 200, ("HEAD", "/ui"): 200, ("HEAD", "/ui/"): 200, ("HEAD", "/"): 302,
    ("POST", "/auth/login"): 400, ("POST", "/auth/logout"): 204, ("GET", "/auth/session"): 401,
}
# 0.8.0: the exempt set grew (the page shell /ui, the redirect /, the three auth routes), see tests/test_auth_middleware.py
EXEMPT = {("GET", "/health"), ("GET", "/meta"), ("GET", "/ui"), ("GET", "/ui/"), ("GET", "/"), ("POST", "/auth/login"), ("POST", "/auth/logout"), ("GET", "/auth/session"),
          ("HEAD", "/health"), ("HEAD", "/meta"), ("HEAD", "/ui"), ("HEAD", "/ui/"), ("HEAD", "/")}  # /ui/ comes from fixes-backend; HEAD routes exist since 0.8.0 (B7)


@pytest.fixture(autouse=True)
def _no_failure_delay(monkeypatch):
    import app.auth

    monkeypatch.setattr(app.auth, "AUTH_FAILURE_DELAY_SECONDS", 0)


@pytest.fixture
def anon(client):
    """Unauthenticated client on the real app (DB override comes from the `client` fixture)."""
    return TestClient(app, headers={})


def assert_challenge(r):
    # 0.8.0 (B9): the Basic challenge is intentionally gone, it is what made the browser show its grey box. The
    # assertion is STRICTER now: still 401 with the same body, and the header must be absent.
    assert r.status_code == 401, (r.request.method, r.request.url, r.status_code, r.text[:200])
    assert "www-authenticate" not in r.headers
    if r.request.method != "HEAD":  # a HEAD response has no body
        assert r.json() == {"detail": "Treba sa prihlásiť."}


# ---- no credentials: every kind of route -------------------------------------------------------------------

@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/trips"), ("GET", "/vehicles"), ("GET", "/settings"), ("GET", "/backup/export"),
        ("POST", "/drivers"), ("DELETE", "/vehicles/1"), ("PUT", "/settings"),
        ("GET", "/assets/airo_default_logo.png"),  # 0.8.0: /ui moved to the exempt set (static shell, no data)
        ("GET", "/docs"), ("GET", "/redoc"), ("GET", "/openapi.json"),
    ],
)
def test_no_header_is_401_with_challenge(anon, method, path):
    assert_challenge(anon.request(method, path))


def test_multipart_posts_without_credentials_are_401(anon):
    assert_challenge(anon.post("/backup/import", files=backup_file({"x": 1})))
    assert_challenge(anon.post("/customers/import-csv", files={"file": ("c.csv", b"name\nA\n", "text/csv")}))


@pytest.mark.parametrize(
    "header",
    [
        {"Authorization": "Basic"},
        {"Authorization": "Basic "},
        {"Authorization": "Bearer abc"},
        {"Authorization": "Basic !!!not-base64!!!"},
        {"Authorization": "Basic " + "bm9jb2xvbg=="},  # "nocolon"
        {"Authorization": "Basic " + "/w=="},  # 0xff, not UTF-8, no colon
        {"Authorization": "Basic " + "/zr/"},  # non-UTF-8 around a colon-less blob
        basic_header("", ""),
        basic_header(TEST_USERNAME, ""),
        basic_header("", TEST_PASSWORD),
        basic_header(TEST_USERNAME, TEST_PASSWORD + "x"),
        basic_header(TEST_USERNAME, TEST_PASSWORD[:-1]),
        basic_header(TEST_USERNAME + "x", TEST_PASSWORD),
        basic_header(TEST_USERNAME.upper(), TEST_PASSWORD),
        basic_header("zly", "zle-heslo-123456"),
    ],
)
def test_wrong_or_malformed_credentials_are_401(anon, header):
    assert_challenge(anon.get("/trips", headers=header))


def test_non_utf8_bytes_around_colon_never_raise(anon):
    import base64

    token = base64.b64encode(b"\xff\xfe:\xff\xfd").decode()
    assert_challenge(anon.get("/trips", headers={"Authorization": f"Basic {token}"}))


def test_right_credentials_work_on_every_kind(anon):
    for path in ["/trips", "/vehicles", "/ui", "/docs", "/redoc", "/openapi.json", "/assets/airo_default_logo.png", "/backup/export"]:
        assert anon.get(path, headers=GOOD).status_code == 200, path


def test_scheme_is_case_insensitive(anon):
    assert anon.get("/trips", headers={"Authorization": GOOD["Authorization"].replace("Basic", "basic")}).status_code == 200


def test_no_challenge_header_is_sent_so_the_browser_shows_no_box(anon):
    # 0.8.0 (B9): replaces the old "challenge header is exact" test; the header is NEVER sent now
    for h in ({}, basic_header(TEST_USERNAME, TEST_PASSWORD + "x")):
        assert "www-authenticate" not in anon.get("/trips", headers=h).headers


# ---- RFC 7617 and UTF-8 -------------------------------------------------------------------------------------

def _mini(username, password):
    from app.auth import BasicAuthMiddleware

    mini = FastAPI()

    @mini.get("/x")
    def x():
        return {"ok": True}

    mini.add_middleware(BasicAuthMiddleware, username=username, password=password)
    return TestClient(mini, headers={})


def test_first_colon_splits_so_password_may_contain_colon():
    c = _mini("anna", "pa:ss:word-123")
    assert c.get("/x", headers=basic_header("anna", "pa:ss:word-123")).status_code == 200
    assert c.get("/x", headers=basic_header("anna", "word-123")).status_code == 401


def test_username_part_with_colon_cannot_authenticate():
    c = _mini("anna", "heslo-1234567")
    # "anna:heslo" + ":" + "1234567" is split at the FIRST colon: name "anna", password "heslo:1234567"
    assert c.get("/x", headers=basic_header("anna:heslo", "1234567")).status_code == 401


def test_non_ascii_password_utf8():
    import app.auth as _auth

    c = _mini("žaneta", "Hesielko-čšž-ľščťžýáí")
    assert c.get("/x", headers=basic_header("žaneta", "Hesielko-čšž-ľščťžýáí")).status_code == 200
    assert c.get("/x", headers=basic_header("žaneta", "Hesielko-csz-lsctzyai")).status_code == 401
    _auth.reset_state()  # round 1 (R2): two WRONG attempts within one second now hit the 1/s failure budget; the test is about encodings
    latin1 = {"Authorization": "Basic " + __import__("base64").b64encode("žaneta:Hesielko-čšž-ľščťžýáí".encode("latin-1", "ignore")).decode()}
    assert c.get("/x", headers=latin1).status_code == 401


# ---- exemptions: exactly GET/HEAD on /health and /meta -----------------------------------------------------

def test_health_and_meta_are_open(anon):
    assert anon.get("/health").json() == {"status": "ok"}
    r = anon.get("/meta")
    assert r.status_code == 200 and "version" in r.json()


def test_head_on_exempt_paths_passes_the_gate(anon):
    # HEAD is exempt from the login. 0.8.0 (B7): the routes now answer HEAD themselves, so it is 200 (it was 405
    # because only the middleware exempted HEAD while the routes were GET-only)
    for path in ("/health", "/meta"):
        r = anon.head(path)
        assert r.status_code == 200 and "www-authenticate" not in r.headers, path


@pytest.mark.parametrize(
    "method,url",
    [("GET", "/health/"), ("GET", "/health?x=1"), ("GET", "/healthz"), ("POST", "/health"), ("GET", "/meta/"),
     ("GET", "/meta?x=1"), ("POST", "/meta"), ("DELETE", "/health"), ("GET", "/HEALTH"),  # "//health" moved to test_odd_raw_paths_are_not_exempt: httpx turns it into GET / which is exempt now
     ("GET", "/health%2F"), ("GET", "/health/../trips")],
)
def test_exemption_is_exact_and_does_not_bypass(anon, method, url):
    assert_challenge(anon.request(method, url, follow_redirects=False))


def test_pinned_app_behaviour_for_near_miss_paths_with_credentials(anon):
    # what the app does once logged in (pinned so that a change is noticed)
    assert anon.get("/health/", headers=GOOD, follow_redirects=False).status_code == 307
    assert anon.get("/health?x=1", headers=GOOD).status_code == 200
    assert anon.get("/healthz", headers=GOOD).status_code == 404
    assert anon.post("/health", headers=GOOD).status_code == 405


# ---- CSRF defence -----------------------------------------------------------------------------------------

DRIVER = {"full_name": "Csrf Driver", "license_number": "CSRF-1"}


def test_cross_site_post_with_valid_credentials_is_403(anon):
    for h in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "http://evil.example"},
              {"Origin": "null"}, {"Origin": "http://testserver:9999"},
              {"Sec-Fetch-Site": "cross-site", "Origin": "http://testserver"}):
        r = anon.post("/drivers", json=DRIVER, headers={**GOOD, **h})
        assert r.status_code == 403, h
        assert r.json() == {"detail": "Požiadavka z inej stránky sa nepovolila."}


def test_sec_fetch_site_present_decides_alone_origin_and_host_are_not_compared(anon):
    # behind a proxy that changes Host the browser still says same-origin; Origin must not be compared then
    for i, h in enumerate(({"Sec-Fetch-Site": "same-origin", "Host": "proxy.internal", "Origin": "https://kniha.example"},
                           {"Sec-Fetch-Site": "none", "Origin": "http://elsewhere.example"})):
        r = anon.post("/drivers", json={**DRIVER, "license_number": f"SF-{i}"}, headers={**GOOD, **h})
        assert r.status_code == 200, (h, r.text)


@pytest.mark.parametrize(
    "origin,host,blocked",
    [
        ("http://evil.example", "testserver", True),
        ("http://testserver", "testserver", False),
        ("http://testserver:8014", "testserver:8014", False),
        ("http://testserver:8014", "testserver", True),
        ("http://TESTSERVER:8014", "testserver:8014", False),
        ("http://testserver:8014", "TestServer:8014", False),
        ("http://[::1]:8000", "[::1]:8000", False),
        ("http://[::1]:8000", "[::1]:9000", True),
        ("null", "testserver", True),
        ("", "testserver", True),
    ],
)
def test_without_sec_fetch_site_origin_must_equal_host(origin, host, blocked):
    from app.auth import BasicAuthMiddleware

    scope = {"method": "POST", "headers": [(b"origin", origin.encode()), (b"host", host.encode())]}
    assert BasicAuthMiddleware._is_cross_site(scope) is blocked


def test_neither_header_passes_and_safe_methods_are_never_blocked():
    from app.auth import BasicAuthMiddleware

    assert BasicAuthMiddleware._is_cross_site({"method": "POST", "headers": [(b"host", b"testserver")]}) is False
    assert BasicAuthMiddleware._is_cross_site({"method": "GET", "headers": [(b"origin", b"http://evil.example")]}) is False


def test_cross_site_multipart_import_and_delete_and_put_are_403(anon):
    h = {**GOOD, "Origin": "http://evil.example"}
    assert anon.post("/backup/import", files=backup_file({"x": 1}), headers=h).status_code == 403
    assert anon.delete("/vehicles/1", headers=h).status_code == 403
    assert anon.put("/settings", json={}, headers=h).status_code == 403


def test_same_origin_post_is_allowed(anon):
    for h in ({"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"}, {"Origin": "http://testserver"}, {}):
        r = anon.post("/drivers", json={**DRIVER, "license_number": f"L-{len(h)}-{id(h)}"}, headers={**GOOD, **h})
        assert r.status_code == 200, (h, r.text)


def test_cross_site_get_is_not_blocked_and_csrf_is_checked_before_credentials(anon):
    # 0.8.0 (B9): the order flipped on purpose (design: CSRF BEFORE credentials, so a foreign page cannot make the
    # server spend its failure delay or budget). Wrong credentials from a foreign origin are now a 403, not a 401.
    assert anon.get("/trips", headers={**GOOD, "Sec-Fetch-Site": "cross-site", "Origin": "http://evil.example"}).status_code == 200
    bad = basic_header("zly", "zle-heslo-123456")
    r = anon.post("/drivers", json=DRIVER, headers={**bad, "Origin": "http://evil.example"})
    assert r.status_code == 403 and r.json() == {"detail": "Požiadavka z inej stránky sa nepovolila."}


# ---- structure ---------------------------------------------------------------------------------------------

def test_middleware_is_pure_asgi_and_registered():
    from app.auth import BasicAuthMiddleware

    assert not issubclass(BasicAuthMiddleware, BaseHTTPMiddleware)
    # round 2 B4 added the small pure-ASGI NoStoreMiddleware (Cache-Control: no-store); the login middleware is still registered
    # and is the only other one (the list is outermost first)
    from app.auth import NoStoreMiddleware

    assert not issubclass(NoStoreMiddleware, BaseHTTPMiddleware)
    assert [m.cls for m in app.user_middleware] == [NoStoreMiddleware, BasicAuthMiddleware]


def test_failure_waits_before_answering(monkeypatch):
    import app.auth

    delays = []
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        delays.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(app.auth.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(app.auth, "AUTH_FAILURE_DELAY_SECONDS", 1.0)
    # 0.8.0 (B9): nothing sent = immediate 401 (no delay); the 1 s delay is for WRONG credentials
    assert _mini("a", "heslo-1234567").get("/x").status_code == 401
    assert delays == []
    assert _mini("a", "heslo-1234567").get("/x", headers=basic_header("a", "wrong-password-1")).status_code == 401
    assert delays == [1.0]
    assert _mini("a", "heslo-1234567").get("/x", headers=basic_header("a", "heslo-1234567")).status_code == 200
    assert delays == [1.0]


def test_default_failure_delay_is_one_second():
    # the autouse fixture sets the constant to 0 for the other tests; read the real value from a fresh import
    code = "import app.auth as a; print(a.AUTH_FAILURE_DELAY_SECONDS)"
    import os

    env = {k: v for k, v in os.environ.items()}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "1.0"


def test_failed_http_request_awaits_the_delay_once_and_success_and_exempt_do_not(anon, monkeypatch):
    import app.auth

    calls = []

    async def recorder(seconds):
        calls.append(seconds)

    monkeypatch.setattr(app.auth.asyncio, "sleep", recorder)
    monkeypatch.setattr(app.auth, "AUTH_FAILURE_DELAY_SECONDS", 1.0)
    assert anon.get("/trips").status_code == 401
    assert calls == []  # 0.8.0 (B9): nothing sent = no delay
    assert anon.get("/trips", headers=basic_header(TEST_USERNAME, TEST_PASSWORD + "x")).status_code == 401
    assert calls == [1.0]
    assert anon.get("/trips", headers=GOOD).status_code == 200
    assert anon.get("/health").status_code == 200 and anon.get("/meta").status_code == 200
    assert anon.head("/health").status_code == 200  # 0.8.0 (B7): was 405, the route answers HEAD now
    assert calls == [1.0]


def test_websocket_without_credentials_is_closed():
    from starlette.websockets import WebSocketDisconnect

    mini = _mini("a", "heslo-1234567")
    with pytest.raises(WebSocketDisconnect):
        with mini.websocket_connect("/ws"):
            pass


def test_lifespan_passes_through():
    with _mini("a", "heslo-1234567") as c:  # runs startup/shutdown through the middleware
        assert c.get("/x", headers=basic_header("a", "heslo-1234567")).status_code == 200


def _all_route_requests():
    out = []

    def fill(path):
        import re

        return re.sub(r"\{[^}]+\}", "1", path)

    def walk(routes, prefix=""):
        for r in routes:
            if isinstance(r, Mount):
                out.append(("GET", prefix + r.path + "/x"))
                walk(getattr(r, "routes", []) or [], prefix + r.path)
                continue
            for m in sorted(getattr(r, "methods", None) or ["GET"]):
                out.append((m, prefix + fill(r.path)))

    walk(app.routes)
    return out


def test_every_route_except_the_exempt_ones_requires_login(anon):
    reqs = _all_route_requests()
    assert len(reqs) > 50 and ("GET", "/health") in reqs and ("GET", "/meta") in reqs and ("POST", "/backup/import") in reqs
    for method, path in reqs:
        if (method, path) in EXEMPT:  # 0.8.0 (B9): the exempt set grew; each one must give its EXACT status without a login
            r = anon.request(method, path, follow_redirects=False)
            assert r.status_code == EXEMPT_STATUS[(method, path)], (method, path, r.status_code)
            if (method, path) == ("GET", "/auth/session"):  # the route itself answers 401 without a cookie, with its own body
                assert r.json() == {"detail": "Treba sa prihlásiť."}
            continue
        assert_challenge(anon.request(method, path, follow_redirects=False))


# ---- no secret anywhere ----------------------------------------------------------------------------------

def test_password_never_appears_in_any_response_or_log(anon, caplog, seed):
    caplog.set_level(logging.DEBUG)
    texts = []
    for path in ["/settings", "/meta", "/health", "/backup/export", "/openapi.json", "/vehicles", "/assets/missing.png"]:
        texts.append(anon.get(path, headers=GOOD).text)
    texts.append(anon.post("/vehicles", json={}, headers=GOOD).text)  # 422
    texts.append(anon.get("/nope", headers=GOOD).text)  # 404
    bad = basic_header(TEST_USERNAME, TEST_PASSWORD + "x")
    r = anon.get("/trips", headers=bad)
    texts.append(r.text + str(r.headers))
    texts.append(anon.get("/trips").text)
    texts.append(caplog.text)
    token = GOOD["Authorization"].split()[1]
    for t in texts:
        assert TEST_PASSWORD not in t and token not in t


# ---- configuration: fail closed --------------------------------------------------------------------------

def _settings(**env):
    from app.config import Settings

    return Settings(**env)


@pytest.mark.parametrize(
    "username,password,variable",
    [
        ("", "dlhe-heslo-123", "APP_USERNAME"),
        ("anna", "", "APP_PASSWORD"),
        ("anna", "krátke123", "APP_PASSWORD"),  # 9 characters
        ("an:na", "dlhe-heslo-123", "APP_USERNAME"),
        ("   ", "dlhe-heslo-123", "APP_USERNAME"),
        ("anna", " " * 10, "APP_PASSWORD"),
        ("anna", "  abcdefgh  ", "APP_PASSWORD"),  # only 8 real characters
    ],
)
def test_settings_refuse_bad_credentials_and_name_the_variable_without_the_value(username, password, variable):
    from app.config import ConfigError

    with pytest.raises(ConfigError) as e:
        _settings(app_username=username, app_password=password)
    msg = str(e.value)
    assert variable in msg and "\n" not in msg
    assert (password not in msg) or password == ""


def test_ten_character_password_is_accepted_and_not_in_repr():
    s = _settings(app_username="anna", app_password="1234567890")
    assert "1234567890" not in repr(s)


def test_short_password_message_explains_edge_spaces():
    from app.config import ConfigError

    with pytest.raises(ConfigError, match="Medzery na začiatku a na konci sa nepočítajú."):
        _settings(app_username="anna", app_password="  abcdefgh  ")


def test_inner_space_counts_and_credentials_are_kept_exactly_as_configured():
    s = _settings(app_username="anna", app_password="abcdef ghijkl")  # 12 characters with an inner space
    assert s.app_password == "abcdef ghijkl"
    s = _settings(app_username=" anna ", app_password="  abcdefghij  ")
    # round 1 (R5): the NAME is stripped once in config (the login form and Basic must compare the same name);
    # the password is still kept exactly as configured
    assert (s.app_username, s.app_password) == ("anna", "  abcdefghij  ")


def _import_with_env(env_extra, drop=()):
    import os

    env = {k: v for k, v in os.environ.items() if k not in drop and not k.startswith("APP_")}
    env.update(env_extra)
    return subprocess.run([sys.executable, "-c", "import app.main"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)


def test_app_refuses_to_start_without_variables():
    r = _import_with_env({})
    assert r.returncode != 0 and "APP_USERNAME" in r.stderr


def test_app_refuses_to_start_with_short_password_and_does_not_print_it():
    r = _import_with_env({"APP_USERNAME": "anna", "APP_PASSWORD": "kratke-9x"})
    assert r.returncode != 0 and "APP_PASSWORD" in r.stderr and "kratke-9x" not in r.stderr + r.stdout


def test_app_starts_with_valid_variables():
    r = _import_with_env({"APP_USERNAME": "anna", "APP_PASSWORD": "dlhe-heslo-123"})
    assert r.returncode == 0, r.stderr
