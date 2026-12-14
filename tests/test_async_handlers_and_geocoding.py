"""B5: blocking work must not run on the event loop; /distance-estimate pauses between geocode calls (no event-loop
blocking), caches in a bounded dict and maps upstream failures to clear HTTP statuses. Fake transport only: nothing leaves the machine."""
import inspect

import httpx
import pytest

from app import main

REAL_CLIENT = httpx.Client


def test_blocking_handlers_are_plain_def_and_the_restore_is_left_unchanged():
    assert not inspect.iscoroutinefunction(main.upload_logo)
    assert not inspect.iscoroutinefunction(main.import_customers_csv)
    assert not inspect.iscoroutinefunction(main.distance_estimate)
    # import_backup_json was left unchanged on purpose: it is not part of this release (no claim about interleaving)
    assert inspect.iscoroutinefunction(main.import_backup_json)


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache = getattr(main, "_GEOCODE_CACHE", {})
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def pauses(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "_geocode_pause", lambda: calls.append(1), raising=False)
    return calls


def _install(monkeypatch, handler):
    seen = []

    def wrapped(request):
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(main.httpx, "Client", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(wrapped), **kw))
    return seen


def _ok_handler(request):
    if request.url.host == "nominatim.openstreetmap.org":
        q = request.url.params["q"]
        return httpx.Response(200, json=[{"lat": "48.1" if "Base" in q else "48.2", "lon": "17.1"}])
    return httpx.Response(200, json={"routes": [{"distance": 12345.0}]})


def test_distance_estimate_pauses_once_between_the_two_geocode_calls(client, monkeypatch, pauses):
    seen = _install(monkeypatch, _ok_handler)
    r = client.get("/distance-estimate", params={"base_address": "Test Base 1", "destination_address": "Test Dest 2"})
    assert r.status_code == 200, r.text
    assert r.json() == {"one_way_km": 12.3, "roundtrip_km": 24.7}
    assert len(pauses) == 1
    assert [q.url.host for q in seen] == ["nominatim.openstreetmap.org", "nominatim.openstreetmap.org", "router.project-osrm.org"]


def test_geocode_results_are_cached_and_no_pause_is_needed_for_cached_addresses(client, monkeypatch, pauses):
    seen = _install(monkeypatch, _ok_handler)
    params = {"base_address": "Test Base 1", "destination_address": "Test Dest 2"}
    assert client.get("/distance-estimate", params=params).status_code == 200
    n_first = len(seen)
    assert client.get("/distance-estimate", params={"base_address": " test base 1 ", "destination_address": "TEST DEST 2"}).status_code == 200
    assert [q.url.host for q in seen[n_first:]] == ["router.project-osrm.org"]  # only the route is asked again
    assert len(pauses) == 1


def test_geocode_cache_is_bounded(monkeypatch):
    _install(monkeypatch, _ok_handler)
    monkeypatch.setattr(main, "GEOCODE_CACHE_MAX_ENTRIES", 3)
    for i in range(10):
        main.geocode_address(f"Test Street {i}")
    assert len(main._GEOCODE_CACHE) == 3
    assert main._geocode_key("Test Street 9") in main._GEOCODE_CACHE
    assert main._geocode_key("Test Street 0") not in main._GEOCODE_CACHE


@pytest.mark.parametrize(
    "handler,status",
    [
        (lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=req)), 504),
        (lambda req: (_ for _ in ()).throw(httpx.ConnectError("down", request=req)), 502),
        (lambda req: httpx.Response(503), 502),
        (lambda req: httpx.Response(200, content=b"not json"), 502),
        (lambda req: httpx.Response(200, json=[]), 404),
    ],
)
def test_geocode_failures_map_to_http_status_with_slovak_message(client, monkeypatch, pauses, handler, status):
    _install(monkeypatch, handler)
    r = client.get("/distance-estimate", params={"base_address": "Test Base 1", "destination_address": "Test Dest 2"})
    assert r.status_code == status, r.text
    detail = r.json()["detail"]
    assert isinstance(detail, str) and detail and "address not found" not in detail and "Traceback" not in detail


def test_route_not_found_is_404(client, monkeypatch, pauses):
    def handler(request):
        if request.url.host == "nominatim.openstreetmap.org":
            return httpx.Response(200, json=[{"lat": "1", "lon": "2"}])
        return httpx.Response(200, json={"routes": []})

    _install(monkeypatch, handler)
    r = client.get("/distance-estimate", params={"base_address": "Test Base 1", "destination_address": "Test Dest 2"})
    assert r.status_code == 404, r.text


def test_csv_import_still_works_with_given_distances(client, seed, db):
    csv_bytes = "name;address;distance_km\nTest New One;Test New Street 1;12,5\n".encode("utf-8")
    r = client.post("/customers/import-csv", files={"file": ("c.csv", csv_bytes, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1 and r.json()["failed"] == 0


def test_csv_import_uses_the_estimate_when_the_distance_is_missing(client, seed, monkeypatch, pauses):
    _install(monkeypatch, _ok_handler)
    csv_bytes = "name;address\nTest New Two;Test New Street 2\n".encode("utf-8")
    r = client.post("/customers/import-csv", files={"file": ("c.csv", csv_bytes, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1 and r.json()["failed"] == 0, r.json()


def test_logo_upload_validation_still_answers_400(client, seed):
    assert client.post("/settings/logo", files={"file": ("logo.exe", b"x", "application/octet-stream")}).status_code == 400
    assert client.post("/settings/logo", files={"file": ("logo.png", b"", "image/png")}).status_code == 400
