"""GET /trips?fuel_estimate=true (informational estimate, never stored). Synthetic data only."""
import pytest

from app import models

# ---- GET /trips?fuel_estimate=true ----

def _manual(client, plan_id, day, km=100.0, **extra):
    r = client.post("/trips", json={"month_plan_id": plan_id, "trip_date": day, "start_address": "Test Base Street 1, Testville",
                                    "end_address": "Test Destination, Testville", "distance_km": km, **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _refuel(client, vehicle_id, day, liters=40.0, total=60.0, foreign=False):
    r = client.post("/refuels", json={"vehicle_id": vehicle_id, "refuel_date": day, "liters": liters, "total_price_eur": total, "is_foreign": foreign})
    assert r.status_code == 200, r.text


@pytest.fixture
def estimate_data(client, seed, db):
    plan_id = seed["plan_id"]
    vehicle_id = db.get(models.MonthPlan, plan_id).vehicle_id
    _refuel(client, vehicle_id, "2026-03-02", 40, 60)          # 1.50 EUR per litre
    _refuel(client, vehicle_id, "2026-03-12", 40, 80)          # 2.00 EUR per litre
    ids = {
        "early": _manual(client, plan_id, "2026-03-01"),        # before any refuel: unpriced
        "mid": _manual(client, plan_id, "2026-03-10"),          # price of 2026-03-02
        "late": _manual(client, plan_id, "2026-03-12"),         # same-day refuel counts
    }
    client.post(f"/month-plans/{plan_id}/generate", json={"private_km_enabled": True, "private_km_ratio_percent": 10.0})
    return {**seed, "vehicle_id": vehicle_id, "ids": ids}


def test_without_the_flag_the_response_body_is_unchanged(client, estimate_data):
    plan_id = estimate_data["plan_id"]
    plain = client.get("/trips").text
    assert client.get("/trips?fuel_estimate=false").text == plain
    # independent oracle: the untouched per-plan route serialises the same rows in the same order
    assert plain == client.get(f"/month-plans/{plan_id}/trips").text
    assert "fuel_estimate" not in plain and client.get("/trips").json()[0].keys() == client.get(f"/month-plans/{plan_id}/trips").json()[0].keys()


def test_with_the_flag_manual_rows_get_an_estimate_and_other_rows_null(client, estimate_data):
    body = client.get("/trips?fuel_estimate=true").json()
    assert isinstance(body, list)
    by_id = {t["id"]: t for t in body}
    ids = estimate_data["ids"]
    assert by_id[ids["early"]]["fuel_estimate"] == {"litres": 6.0, "price_per_litre": None, "price_date": None, "cost_eur": None}
    assert by_id[ids["mid"]]["fuel_estimate"] == {"litres": 6.0, "price_per_litre": 1.5, "price_date": "2026-03-02", "cost_eur": 9.0}
    assert by_id[ids["late"]]["fuel_estimate"]["price_date"] == "2026-03-12" and by_id[ids["late"]]["fuel_estimate"]["cost_eur"] == 12.0
    others = [t for t in body if t["id"] not in ids.values()]
    assert others and all(t["fuel_estimate"] is None for t in others)
    assert any(t["is_private"] for t in others) and any(t["generated"] and not t["is_private"] for t in others)


def test_flagged_response_is_a_list_with_exactly_one_extra_key_per_row(client, estimate_data):
    plain = client.get("/trips").json()
    flagged = client.get("/trips?fuel_estimate=true").json()
    assert isinstance(flagged, list) and len(flagged) == len(plain)
    assert all(set(f) - set(p) == {"fuel_estimate"} and set(p) <= set(f) for f, p in zip(flagged, plain))


def test_flagged_rows_are_the_unflagged_rows_plus_one_key(client, estimate_data):
    plain = client.get("/trips").json()
    flagged = client.get("/trips?fuel_estimate=true").json()
    assert [{k: v for k, v in t.items() if k != "fuel_estimate"} for t in flagged] == plain


def test_flag_works_with_the_existing_filters(client, estimate_data):
    body = client.get(f"/trips?fuel_estimate=true&mode=manual&month_plan_id={estimate_data['plan_id']}").json()
    assert len(body) == 3 and sum(1 for t in body if t["fuel_estimate"]["cost_eur"] is None) == 1
    empty = client.get("/trips?fuel_estimate=true&year=1999").json()
    assert empty == []


def test_refuel_of_another_month_plan_of_the_same_vehicle_prices_a_later_trip(client, estimate_data, db):
    plan = db.get(models.MonthPlan, estimate_data["plan_id"])
    r = client.post("/month-plans", json={"vehicle_id": plan.vehicle_id, "driver_id": plan.driver_id, "year": 2026, "month": 4,
                                           "base_address": "Test Base Street 1, Testville", "start_odometer_km": 20000, "end_odometer_km": 20500})
    assert r.status_code == 200, r.text
    trip_id = _manual(client, r.json()["id"], "2026-04-03")
    row = next(t for t in client.get("/trips?fuel_estimate=true").json() if t["id"] == trip_id)
    assert row["fuel_estimate"]["price_date"] == "2026-03-12"


def test_vehicle_without_consumption_is_counted_unpriced_not_an_error(client, estimate_data, db):
    vehicle = db.get(models.Vehicle, estimate_data["vehicle_id"])
    vehicle.expected_consumption_l_per_100km = 0
    db.commit()
    body = client.get("/trips?fuel_estimate=true&mode=manual").json()
    assert all(t["fuel_estimate"]["cost_eur"] is None and t["fuel_estimate"]["litres"] is None for t in body)


def test_estimate_is_not_stored(client, estimate_data, db):
    from helpers import table_counts
    columns_before = {t.name: sorted(c.name for c in t.columns) for t in models.Base.metadata.tables.values()}
    counts = table_counts(db)
    client.get("/trips?fuel_estimate=true")
    assert table_counts(db) == counts
    assert not any(c.startswith("fuel") or "estimate" in c for cols in columns_before.values() for c in cols)
    assert "fuel_estimate" not in client.get("/backup/export").text


def test_refuel_of_another_vehicle_does_not_price_this_trip(client, seed, db):
    plan = db.get(models.MonthPlan, seed["plan_id"])
    other = models.Vehicle(plate_number="TEST-002", model="Other Car", expected_consumption_l_per_100km=6.0, tank_capacity_l=50.0)
    db.add(other)
    db.flush()
    other_plan = models.MonthPlan(vehicle_id=other.id, driver_id=plan.driver_id, year=2026, month=3, base_address="Test Base Street 1, Testville",
                                  start_odometer_km=5000, end_odometer_km=5500)
    db.add(other_plan)
    db.commit()
    _refuel(client, other.id, "2026-03-02", 40, 60)            # only the OTHER vehicle has a priced refuel
    trip_id = _manual(client, seed["plan_id"], "2026-03-10")
    row = next(t for t in client.get("/trips?fuel_estimate=true").json() if t["id"] == trip_id)
    assert row["fuel_estimate"] == {"litres": 6.0, "price_per_litre": None, "price_date": None, "cost_eur": None}


def test_only_foreign_refuels_give_no_price_but_litres_are_returned(client, seed, db):
    vehicle_id = db.get(models.MonthPlan, seed["plan_id"]).vehicle_id
    _refuel(client, vehicle_id, "2026-03-02", 40, 60, foreign=True)
    trip_id = _manual(client, seed["plan_id"], "2026-03-10")
    row = next(t for t in client.get("/trips?fuel_estimate=true").json() if t["id"] == trip_id)
    assert row["fuel_estimate"] == {"litres": 6.0, "price_per_litre": None, "price_date": None, "cost_eur": None}


def test_a_refuel_dated_after_the_trip_is_not_used(client, seed, db):
    vehicle_id = db.get(models.MonthPlan, seed["plan_id"]).vehicle_id
    _refuel(client, vehicle_id, "2026-03-11", 40, 60)
    trip_id = _manual(client, seed["plan_id"], "2026-03-10")
    row = next(t for t in client.get("/trips?fuel_estimate=true").json() if t["id"] == trip_id)
    assert row["fuel_estimate"]["cost_eur"] is None and row["fuel_estimate"]["litres"] == 6.0
