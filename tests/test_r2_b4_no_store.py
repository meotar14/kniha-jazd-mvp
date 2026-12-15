"""0.8.0 round 2, B4: personal data and sessions are answered with Cache-Control: no-store."""
import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.mark.parametrize("path", ["/settings", "/users", "/auth/session", "/backup/export", "/trips.csv", "/trips.xlsx"])
def test_personal_data_answers_are_no_store(client, seed, path):
    r = client.get(path)
    assert r.headers.get("cache-control") == "no-store", (path, r.status_code, dict(r.headers))


def test_month_exports_are_no_store(client, seed):
    pid = seed["plan_id"]
    for suffix in ("trips.csv", "trips.xlsx", "full-export.xlsx", "report.csv"):
        r = client.get(f"/month-plans/{pid}/{suffix}")
        assert r.status_code == 200, (suffix, r.status_code)
        assert r.headers.get("cache-control") == "no-store", suffix


def test_error_answers_of_the_login_are_no_store_too(client):
    anonymous = TestClient(main.app, headers={})
    r = anonymous.get("/auth/session")
    assert r.status_code == 401 and r.headers.get("cache-control") == "no-store"
    r = anonymous.get("/users")
    assert r.status_code == 401 and r.headers.get("cache-control") == "no-store"


def test_ui_keeps_its_own_no_cache_and_the_exempt_routes_are_untouched(client, seed):
    # round 3 B11 inverted the rule: /vehicles used to be pinned here as "untouched"; it is personal data and now has
    # no-store (see test_r3_b11_no_store_everywhere.py). The exempt routes below still carry no no-store.
    assert client.get("/ui").headers.get("cache-control") == "no-cache"
    assert "cache-control" not in client.get("/health").headers
    assert "cache-control" not in client.get("/assets/airo_default_logo.png").headers
