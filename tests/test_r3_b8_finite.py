"""0.8.0 round 3, B8: no request model accepts NaN / Infinity / 1e999."""
import pytest

RAW = ['"Infinity"', '"-Infinity"', '"NaN"', "1e999", "-1e999", "Infinity", "NaN"]


def _send(client, method, url, body: dict, field: str, raw: str):
    parts = []
    for k, v in body.items():
        import json
        parts.append(f'"{k}":{raw if k == field else json.dumps(v)}')
    return client.request(method, url, content=("{" + ",".join(parts) + "}").encode(), headers={"content-type": "application/json"})


def _cases(seed):
    pid, vid, did = seed["plan_id"], seed["vehicle_id"], seed["driver_id"]
    trip = {"month_plan_id": pid, "trip_date": "2026-03-05", "start_address": "Test Base Street 1", "end_address": "Test Dest Street 2", "distance_km": 5.0}
    return [
        ("POST", "/trips", trip, "distance_km"),
        ("POST", "/refuels", {"month_plan_id": pid, "refuel_date": "2026-03-05", "liters": 10.0}, "liters"),
        ("POST", "/refuels", {"month_plan_id": pid, "refuel_date": "2026-03-05", "liters": 10.0, "total_price_eur": 1.0}, "total_price_eur"),
        ("POST", "/vehicles", {"plate_number": "ZZ-999", "model": "M", "expected_consumption_l_per_100km": 6.0, "tank_capacity_l": 40.0}, "expected_consumption_l_per_100km"),
        ("POST", "/vehicles", {"plate_number": "ZZ-999", "model": "M", "expected_consumption_l_per_100km": 6.0, "tank_capacity_l": 40.0}, "tank_capacity_l"),
        ("PUT", f"/vehicles/{vid}", {"plate_number": "ZZ-998", "model": "M", "expected_consumption_l_per_100km": 6.0, "tank_capacity_l": 40.0}, "tank_capacity_l"),
        ("POST", "/month-plans", {"vehicle_id": vid, "driver_id": did, "year": 2027, "month": 1, "base_address": "Test Base Street 1", "private_km_ratio_percent": 10.0}, "private_km_ratio_percent"),
        ("POST", "/customers", {"name": "N", "address": "Ulica 1", "distance_from_base_km": 5.0}, "distance_from_base_km"),
        ("PUT", f"/customers/{seed['customer_ids'][0]}", {"name": "N", "address": "Ulica 1", "distance_from_base_km": 5.0}, "distance_from_base_km"),
        ("PUT", f"/trips/__TRIP__", trip, "distance_km"),
        ("POST", f"/month-plans/{pid}/generate", {"private_km_enabled": True, "private_km_ratio_percent": 10.0}, "private_km_ratio_percent"),
    ]


@pytest.mark.parametrize("raw", RAW)
def test_every_numeric_request_field_refuses_non_finite(client, seed, raw):
    # a real trip so that PUT /trips/{id} reaches validation
    t = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-05", "start_address": "Test Base Street 1", "end_address": "Test Dest Street 2", "distance_km": 5.0})
    trip_id = t.json()["id"]
    for method, url, body, field in _cases(seed):
        url = url.replace("__TRIP__", str(trip_id))
        r = _send(client, method, url, body, field, raw)
        assert r.status_code == 422, (method, url, field, raw, r.status_code, r.text[:200])
        assert "Zadaj konečné číslo." in r.text or "Zadaj číslo." in r.text or "Hodnota" in r.text, r.text


def test_bad_values_never_stored(client, seed, db):
    from app import models
    before = db.query(models.Trip).count()
    _send(client, "POST", "/trips", _cases(seed)[0][2], "distance_km", "1e999")
    db.expire_all()
    assert db.query(models.Trip).count() == before


def test_valid_values_unchanged(client, seed):
    r = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-05", "start_address": "Test Base Street 1", "end_address": "Test Dest Street 2", "distance_km": 5.5})
    assert r.status_code == 200
