"""0.8.0 B6: every route has an explicit role decision; role x route matrix with real cookie logins (no Basic shim)."""
import re

import pytest
from fastapi.routing import APIRoute
from starlette.routing import Mount

from app import auth
from app.main import app
from auth_helpers import ADMIN_PASSWORD, USER_PASSWORD, anon_client, logged_in_client, make_user
from conftest import TEST_AUTH_HEADERS, TEST_PASSWORD, TEST_USERNAME

NOT_ADMIN = {"detail": "Na túto akciu treba oprávnenie správcu."}

# The decision table of the design, written out. A NEW route that is in neither set makes the test below fail.
ADMIN_ONLY = {
    ("GET", "/users"), ("POST", "/users"), ("PUT", "/users/{user_id}"), ("PUT", "/users/{user_id}/password"),
    ("POST", "/users/{user_id}/unlock"), ("DELETE", "/users/{user_id}"),
    ("GET", "/backup/export"), ("POST", "/backup/import"),
    ("PUT", "/settings"), ("POST", "/settings/logo"),
    ("POST", "/vehicles"), ("PUT", "/vehicles/{vehicle_id}"), ("DELETE", "/vehicles/{vehicle_id}"), ("POST", "/vehicles/bulk-delete"),
    ("POST", "/drivers"), ("PUT", "/drivers/{driver_id}"), ("DELETE", "/drivers/{driver_id}"), ("POST", "/drivers/bulk-delete"),
    ("POST", "/holidays"), ("DELETE", "/holidays/{holiday_id}"),
}
USER_AND_ADMIN = {
    ("GET", "/settings"), ("GET", "/holidays"), ("GET", "/assets/{filename}"), ("GET", "/distance-estimate"),
    ("GET", "/vehicles"), ("GET", "/vehicles/consumption-summary"), ("GET", "/drivers"),
    ("POST", "/customers"), ("GET", "/customers"), ("PUT", "/customers/{customer_id}"), ("POST", "/customers/bulk-generation"),
    ("DELETE", "/customers/{customer_id}"), ("POST", "/customers/import-csv"), ("POST", "/customers/bulk-delete"),
    ("POST", "/month-plans"), ("GET", "/month-plans"), ("PUT", "/month-plans/{month_plan_id}"), ("DELETE", "/month-plans/{month_plan_id}"),
    ("POST", "/month-plans/bulk-delete"), ("POST", "/month-plans/{month_plan_id}/generate"), ("GET", "/month-plans/{month_plan_id}/report"),
    ("GET", "/month-plans/{month_plan_id}/trips.csv"), ("GET", "/month-plans/{month_plan_id}/trips.xlsx"),
    ("GET", "/month-plans/{month_plan_id}/full-export.xlsx"), ("GET", "/month-plans/{month_plan_id}/report.csv"),
    ("GET", "/month-plans/{month_plan_id}/refuels"), ("GET", "/month-plans/{month_plan_id}/trips"),
    ("POST", "/refuels"), ("POST", "/refuels/scan"), ("PUT", "/refuels/{refuel_id}"), ("DELETE", "/refuels/{refuel_id}"), ("POST", "/refuels/bulk-delete"),
    ("POST", "/trips"), ("GET", "/trips"), ("PUT", "/trips/{trip_id}"), ("DELETE", "/trips/{trip_id}"), ("POST", "/trips/bulk-delete"),
    ("GET", "/trips.csv"), ("GET", "/trips.xlsx"),
    # framework routes (logged-in users)
    ("GET", "/openapi.json"), ("GET", "/docs"), ("GET", "/docs/oauth2-redirect"), ("GET", "/redoc"),
}
# no role decision needed: open without login or the auth routes themselves (own rules, see test_auth_*)
OPEN_OR_AUTH = {
    ("GET", "/health"), ("GET", "/meta"), ("GET", "/ui"), ("GET", "/"),
    ("POST", "/auth/login"), ("POST", "/auth/logout"), ("GET", "/auth/session"), ("POST", "/auth/password"),
}


# routes that only exist after the merge with the fixes-backend branch (GET /ui/ is exempt there as well)
OPTIONAL = {("GET", "/ui/")}
OPEN_OR_AUTH |= OPTIONAL


def _routes():
    out = []
    for route in app.routes:
        assert not isinstance(route, Mount), f"a Mount ({route.path}) needs its own decision"
        for method in sorted((getattr(route, "methods", None) or set()) - {"HEAD", "OPTIONS"}):
            out.append((method, route.path, route))
    return out


def _is_admin_guarded(route) -> bool:
    deps = list(getattr(route, "dependencies", None) or [])
    return any(d.dependency is auth.require_admin for d in deps)


def test_no_route_defaults_to_user_every_route_has_an_explicit_decision():
    decided = ADMIN_ONLY | USER_AND_ADMIN | OPEN_OR_AUTH
    seen = {(m, p) for m, p, _ in _routes()}
    assert not (ADMIN_ONLY & USER_AND_ADMIN) and not (OPEN_OR_AUTH & (ADMIN_ONLY | USER_AND_ADMIN))
    undecided = sorted(seen - decided)
    assert undecided == [], f"routes without a role decision: {undecided}"
    stale = sorted(decided - seen - OPTIONAL)
    assert stale == [], f"decision table lists routes that do not exist: {stale}"


def test_admin_routes_carry_the_admin_dependency_and_the_others_do_not():
    for method, path, route in _routes():
        guarded = _is_admin_guarded(route)
        if (method, path) in ADMIN_ONLY:
            assert guarded, f"{method} {path} must require admin"
        elif (method, path) in USER_AND_ADMIN:
            assert not guarded, f"{method} {path} is open to plain users"


def _fill(path):
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.fixture
def clients(client, db):
    make_user(db, "anna", "user")
    make_user(db, "boss", "admin", password=ADMIN_PASSWORD)
    return {"user": logged_in_client("anna", USER_PASSWORD), "admin": logged_in_client("boss", ADMIN_PASSWORD),
            "emergency": logged_in_client(TEST_USERNAME, TEST_PASSWORD), "anon": anon_client()}


def _call(c, method, path):
    kwargs = {}
    if (method, path) == ("POST", "/refuels/scan"):  # a raw body with a real content type, not JSON
        return c.post(path, content=b"%PDF-1.4 synthetic", headers={"content-type": "application/pdf"}, follow_redirects=False)
    if method in ("POST", "PUT") and "import" not in path and "logo" not in path:
        kwargs["json"] = {}
    return c.request(method, _fill(path), follow_redirects=False, **kwargs)


def test_role_user_is_refused_on_every_admin_route_with_the_exact_message(clients):
    for method, path in sorted(ADMIN_ONLY):
        r = _call(clients["user"], method, path)
        assert r.status_code == 403 and r.json() == NOT_ADMIN, (method, path, r.status_code, r.text[:120])


def test_admin_and_emergency_are_never_refused_by_the_role_check(clients):
    for who in ("admin", "emergency"):
        for method, path in sorted(ADMIN_ONLY):
            r = _call(clients[who], method, path)
            assert not (r.status_code == 403 and r.text.startswith('{"detail":"Na túto')), (who, method, path)
            assert r.status_code != 401, (who, method, path)


def test_role_user_passes_the_role_check_on_every_user_route(clients):
    for method, path in sorted(USER_AND_ADMIN):
        r = _call(clients["user"], method, path)
        assert r.status_code not in (401, 403), (method, path, r.status_code, r.text[:120])


def test_everybody_logged_in_gets_the_plain_reads(clients):
    for who in ("user", "admin", "emergency"):
        for path in ("/trips", "/vehicles", "/drivers", "/settings", "/holidays", "/customers", "/month-plans"):
            assert clients[who].get(path).status_code == 200, (who, path)


def test_nobody_logged_in_is_401_on_every_protected_route(clients):
    exempt = OPEN_OR_AUTH
    for method, path, _ in _routes():
        if (method, path) in exempt:
            continue
        r = _call(clients["anon"], method, path)
        assert r.status_code == 401, (method, path, r.status_code)


def test_the_shim_client_is_the_emergency_admin_not_a_role_test(client):
    # documents why role tests must use TestClient(app, headers={}): the default client sends Basic for the emergency admin
    from fastapi.testclient import TestClient

    assert TestClient(app).get("/users").status_code == 200
    assert TestClient(app, headers={}).get("/users").status_code == 401


def test_a_new_route_without_a_decision_is_detected(monkeypatch):
    # mutation guard for the enumeration test itself: add a route, the first test must fail
    @app.get("/zz-new-route")
    def _new():
        return {}

    try:
        with pytest.raises(AssertionError):
            test_no_route_defaults_to_user_every_route_has_an_explicit_decision()
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != "/zz-new-route"]
