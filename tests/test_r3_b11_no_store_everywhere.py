"""0.8.0 round 3, B11: every answer is no-store except /ui, /ui/, /assets/*, /health, /meta and /."""
import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.mark.parametrize("path", ["/customers", "/drivers", "/vehicles", "/trips", "/month-plans", "/holidays", "/settings", "/users"])
def test_data_lists_are_no_store(client, seed, path):
    r = client.get(path)
    assert r.status_code == 200, (path, r.status_code)
    assert r.headers["cache-control"] == "no-store"


def test_month_plan_refuels_trips_report_are_no_store(client, seed):
    pid = seed["plan_id"]
    for path in (f"/month-plans/{pid}/refuels", f"/month-plans/{pid}/report", f"/month-plans/{pid}/trips"):
        r = client.get(path)
        assert r.headers.get("cache-control") == "no-store", (path, r.status_code)


def test_errors_and_writes_are_no_store(client, seed):
    assert client.get("/customers/999999").headers.get("cache-control") == "no-store"  # 404/405
    assert client.post("/customers", json={}).headers["cache-control"] == "no-store"  # 422
    assert TestClient(main.app, headers={}).get("/vehicles").headers["cache-control"] == "no-store"  # 401


@pytest.mark.parametrize("path", ["/ui", "/ui/", "/health", "/meta", "/assets/airo_default_logo.png"])
def test_exempt_routes_carry_no_no_store(client, seed, path):
    assert client.get(path).headers.get("cache-control") != "no-store"


def test_root_redirect_is_exempt(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 302 and "cache-control" not in r.headers


def test_an_own_cache_control_is_kept():
    import asyncio

    from app.auth import NoStoreMiddleware

    seen = []

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"cache-control", b"max-age=5")]})

    async def send(message):
        seen.append(message)

    asyncio.run(NoStoreMiddleware(inner)({"type": "http", "path": "/vehicles"}, None, send))
    assert seen[0]["headers"] == [(b"cache-control", b"max-age=5")]
