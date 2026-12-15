"""0.8.0 integration cross-checks: the page (app/static/index.html) against the real server, written after the four
streams were merged (none of them saw the others' code). Invented users only, fast hashing."""
import io
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from starlette.routing import Route

from app import auth, auth_routes, main, models, passwords
from app.auth import require_admin
from app.main import app
from auth_helpers import ADMIN_PASSWORD, USER_PASSWORD, anon_client, login, logged_in_client, make_user
from conftest import TEST_PASSWORD, TEST_USERNAME

HTML = (Path(__file__).resolve().parent.parent / "app" / "static" / "index.html").read_text(encoding="utf-8")

CALL = re.compile(
    r"""(?P<fn>callApi|apiFetch|fetch|openDownload|window\.open)\(\s*[`"](?P<path>/[^`"]*)[`"]\s*"""
    r"""(?:,\s*(?:"(?P<m1>[A-Z]+)"|\{[^}]*?method:\s*"(?P<m2>[A-Z]+)"))?"""
)


def page_calls() -> set[tuple[str, str]]:
    found = set()
    for m in CALL.finditer(HTML):
        path = m.group("path").split("?")[0]
        path = re.sub(r"\$\{[^}]*\}", "{x}", path)
        method = m.group("m1") or m.group("m2") or "GET"
        found.add((method, path))
    return found


def route_table() -> dict[tuple[str, str], bool]:
    """(method, path template) -> needs admin."""
    table = {}
    for r in app.routes:
        if not isinstance(r, (APIRoute, Route)):
            continue
        admin = isinstance(r, APIRoute) and any(d.call is require_admin for d in r.dependant.dependencies)
        for method in r.methods or []:
            table[(method, re.sub(r"\{[^}:]+(:[^}]*)?\}", "{x}", r.path))] = admin
    return table


# What the page decides is admin-only (hidden for the role `user`): the `.admin-only` blocks and the guarded controls.
PAGE_ADMIN = {
    ("PUT", "/settings"), ("POST", "/settings/logo"), ("GET", "/backup/export"), ("POST", "/backup/import"),
    ("POST", "/holidays"), ("DELETE", "/holidays/{x}"),
    ("POST", "/vehicles"), ("PUT", "/vehicles/{x}"), ("DELETE", "/vehicles/{x}"), ("POST", "/vehicles/bulk-delete"),
    ("POST", "/drivers"), ("PUT", "/drivers/{x}"), ("DELETE", "/drivers/{x}"), ("POST", "/drivers/bulk-delete"),
    ("GET", "/users"), ("POST", "/users"), ("PUT", "/users/{x}"), ("DELETE", "/users/{x}"),
    ("POST", "/users/{x}/unlock"), ("PUT", "/users/{x}/password"),
}


def test_page_found_a_sane_number_of_calls():
    assert len(page_calls()) >= 45, sorted(page_calls())


def test_every_url_and_method_the_page_calls_exists_on_the_server():
    table = route_table()
    missing = sorted(c for c in page_calls() if c not in table)
    assert not missing, f"the page calls routes the server does not have: {missing}"


def test_admin_decision_of_the_page_matches_require_admin():
    table = route_table()
    called = page_calls()
    page_says_admin_but_open = sorted(c for c in PAGE_ADMIN if c in table and not table[c])
    assert not page_says_admin_but_open, f"hidden in the page, but the server lets a plain user in: {page_says_admin_but_open}"
    server_admin_not_hidden = sorted(c for c in called if table.get(c) and c not in PAGE_ADMIN)
    assert not server_admin_not_hidden, f"server requires admin, the page does not treat it so: {server_admin_not_hidden}"
    assert PAGE_ADMIN <= set(table), sorted(PAGE_ADMIN - set(table))


@pytest.fixture(autouse=True)
def _fast(fast_hashing, monkeypatch):
    monkeypatch.setattr(auth, "AUTH_FAILURE_DELAY_SECONDS", 0)


# ---- wire format: the keys the page reads ------------------------------------------------------------------------

SESSION_KEYS = {"name", "display_name", "role", "emergency", "must_change_password", "features"}


def test_session_and_login_answer_exactly_the_keys_the_page_reads(client, db):
    make_user(db, "anna", "admin", password=ADMIN_PASSWORD)
    c = anon_client()
    r = login(c, "anna", ADMIN_PASSWORD)
    assert r.status_code == 200
    assert r.json().keys() >= {"name", "role", "must_change_password"}
    s = c.get("/auth/session")
    assert s.status_code == 200 and set(s.json()) == SESSION_KEYS
    assert anon_client().get("/auth/session").status_code == 401
    em = logged_in_client(TEST_USERNAME, TEST_PASSWORD).get("/auth/session").json()
    assert set(em) == SESSION_KEYS and em["emergency"] is True and em["role"] == "admin"


def test_users_list_has_the_keys_the_page_reads(client, db):
    make_user(db, "boss", "admin", password=ADMIN_PASSWORD)
    make_user(db, "anna")
    data = logged_in_client("boss", ADMIN_PASSWORD).get("/users").json()
    assert set(data) == {"emergency", "users"}, set(data)  # the page reads data.users and data.emergency
    assert isinstance(data["emergency"], dict) and data["emergency"].get("name")
    assert isinstance(data["users"], list) and len(data["users"]) == 2
    page_reads = {"id", "name", "display_name", "role", "is_active", "must_change_password", "last_login_at", "locked_for_seconds"}
    for row in data["users"]:
        assert page_reads <= set(row), (page_reads - set(row), row)


def test_login_lock_429_body_and_header(client, db):
    make_user(db, "anna")
    c = anon_client()
    for _ in range(auth_routes.NAME_FAIL_LIMIT if hasattr(auth_routes, "NAME_FAIL_LIMIT") else 10):
        login(c, "anna", "zle-heslo-1234567")
    r = login(c, "anna", "zle-heslo-1234567")
    if r.status_code == 401:  # the global budget may answer first in a tight loop: keep going
        for _ in range(30):
            r = login(c, "anna", "zle-heslo-1234567")
            if r.status_code == 429:
                break
    assert r.status_code == 429, r.status_code
    body = r.json()
    assert isinstance(body["detail"], str) and isinstance(body["retry_after"], int) and "busy" not in body
    assert int(r.headers["retry-after"]) >= 1


def test_busy_429_has_busy_true_detail_and_retry_after(client, db, monkeypatch):
    make_user(db, "anna")

    async def busy(fn, *args):
        raise passwords.HashBusy("full")

    monkeypatch.setattr(passwords.limiter, "run", busy)
    r = login(anon_client(), "anna", USER_PASSWORD)
    assert r.status_code == 429
    body = r.json()
    assert body["busy"] is True and isinstance(body["detail"], str) and isinstance(body["retry_after"], int)


def test_must_change_403_has_a_string_detail_and_session_flags_it(client, db):
    make_user(db, "anna", must_change=True)
    c = anon_client()
    assert login(c, "anna", USER_PASSWORD).status_code == 200
    assert c.get("/auth/session").json()["must_change_password"] is True
    r = c.get("/trips")
    assert r.status_code == 403 and r.json() == {"detail": "Najprv si zmeň heslo."}
    ch = c.post("/auth/password", json={"current_password": USER_PASSWORD, "new_password": "Nove-Heslo-Dlhe-1234"})
    assert ch.status_code in (200, 204), ch.text
    assert c.get("/auth/session").json()["must_change_password"] is False
    assert c.get("/trips").status_code == 200


def test_plain_user_gets_403_with_detail_on_admin_routes(client, db):
    make_user(db, "anna")
    c = logged_in_client("anna", USER_PASSWORD)
    for method, path in [("GET", "/users"), ("GET", "/backup/export"), ("POST", "/holidays")]:
        r = c.request(method, path, json={} if method == "POST" else None)
        assert r.status_code == 403 and isinstance(r.json()["detail"], str), (method, path, r.status_code)


def test_csv_import_answer_has_problem_rows_and_errors_total(client, monkeypatch):
    def _fail(*a, **k):
        raise RuntimeError("no network")

    monkeypatch.setattr(main, "distance_estimate", _fail)
    csv = "name,address,distance_km\nAlfa,Ulica 1 Mesto,10\nAlfa,Ulica 1 Mesto,12\nGama,Ulica 3 Mesto,abc\n"
    r = client.post("/customers/import-csv", files={"file": ("c.csv", csv.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert {"created", "updated", "failed", "errors", "errors_total", "problem_rows"} <= set(d)
    assert isinstance(d["problem_rows"], int) and isinstance(d["errors_total"], int) and d["problem_rows"] <= d["errors_total"]
    assert d["errors"] and all({"row", "reason"} <= set(e) for e in d["errors"])


def test_ui_routes_are_served_without_login(client):
    for path in ("/ui", "/ui/"):
        r = anon_client().get(path)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"], path
    r = anon_client().get("/", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/ui"
