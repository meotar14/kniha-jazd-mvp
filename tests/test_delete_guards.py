"""B7: bulk driver delete must skip default drivers; customer delete must detach copies (source_customer_id) without touching them otherwise.
Run with FK ON and OFF: ON the old code answered 500 (IntegrityError), OFF it silently left dangling ids."""
from datetime import datetime

from app import models

OLD = datetime(2020, 1, 1, 12, 0, 0)


def _second_vehicle_with_default_driver(db):
    driver = models.Driver(full_name="Test Driver Two", license_number="TEST-LIC-002")
    db.add(driver)
    db.flush()
    vehicle = models.Vehicle(plate_number="TEST-002", model="Test Car Two", expected_consumption_l_per_100km=5.0, tank_capacity_l=40.0, default_driver_id=driver.id)
    db.add(vehicle)
    db.commit()
    return driver.id, vehicle.id


def test_bulk_delete_drivers_skips_default_driver_of_a_vehicle(client, seed, db):
    default_id, vehicle_id = _second_vehicle_with_default_driver(db)
    free = models.Driver(full_name="Test Driver Three", license_number="TEST-LIC-003")
    db.add(free)
    db.commit()
    free_id = free.id

    r = client.post("/drivers/bulk-delete", json={"ids": [default_id, free_id, seed["driver_id"], 9999]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deleted"] == 1, body
    skipped = {s["id"]: s["reason"] for s in body["skipped"]}
    assert skipped == {default_id: "default driver of a vehicle", seed["driver_id"]: "used in month plans"}, body

    db.expire_all()
    assert db.get(models.Driver, default_id) is not None
    assert db.get(models.Vehicle, vehicle_id).default_driver_id == default_id
    assert db.get(models.Driver, free_id) is None


def _copy_of_customer(db, seed, updated_at=OLD):
    copy = models.Customer(
        name="Customer Alpha", address="Customer Alpha Street 1, Testville", distance_from_base_km=10.0,
        vehicle_id=seed["vehicle_id"], source_customer_id=seed["customer_ids"][0], created_at=OLD, updated_at=updated_at,
    )
    db.add(copy)
    db.commit()
    return copy.id


def test_delete_customer_detaches_copies_and_keeps_their_updated_at(client, seed, db):
    copy_id = _copy_of_customer(db, seed)
    r = client.delete(f"/customers/{seed['customer_ids'][0]}")
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(models.Customer, seed["customer_ids"][0]) is None
    copy = db.get(models.Customer, copy_id)
    assert copy is not None
    assert copy.source_customer_id is None
    assert copy.updated_at == OLD
    assert (copy.name, copy.vehicle_id, copy.distance_from_base_km) == ("Customer Alpha", seed["vehicle_id"], 10.0)


def test_bulk_delete_customers_detaches_copies_and_reports_skipped(client, seed, db):
    copy_id = _copy_of_customer(db, seed)
    # a customer used in a trip stays and is reported as skipped
    used_id = seed["customer_ids"][1]
    r = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-02", "customer_id": used_id, "start_address": "Test Start", "end_address": "Test End", "distance_km": 5.0})
    assert r.status_code == 200, r.text

    r = client.post("/customers/bulk-delete", json={"ids": [seed["customer_ids"][0], used_id, 9999]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deleted"] == 1, body
    assert body["skipped"] == [{"id": used_id, "reason": "used in trips"}], body
    db.expire_all()
    assert db.get(models.Customer, seed["customer_ids"][0]) is None
    assert db.get(models.Customer, used_id) is not None
    copy = db.get(models.Customer, copy_id)
    assert copy.source_customer_id is None and copy.updated_at == OLD


def test_bulk_delete_source_and_its_copy_together(client, seed, db):
    copy_id = _copy_of_customer(db, seed)
    r = client.post("/customers/bulk-delete", json={"ids": [seed["customer_ids"][0], copy_id]})
    assert r.status_code == 200, r.text
    assert r.json()["deleted"] == 2
    db.expire_all()
    assert db.get(models.Customer, copy_id) is None
