"""B6: a duplicate create answers 409 (not 500). Primary path is an explicit lookup, so the tests also run on a
database WITHOUT the unique constraints (the live database may lack them): the unique indexes are dropped first."""
import pytest
from sqlalchemy import text

from app import models


@pytest.fixture
def client_no_uniques(fk_mode):
    """App on a database whose tables were created WITHOUT any unique constraint (what the live DB may look like)."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from sqlalchemy.schema import UniqueConstraint

    from app.db import Base, get_db
    from app.main import app

    removed = []
    for table in Base.metadata.tables.values():
        for c in list(table.constraints):
            if isinstance(c, UniqueConstraint):
                table.constraints.discard(c)
                removed.append((table, c))
    try:
        eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=eng)
    finally:
        for table, c in removed:
            table.constraints.add(c)
    with eng.connect() as conn:
        assert not conn.execute(text("SELECT 1 FROM sqlite_master WHERE sql LIKE '%UNIQUE%'")).fetchall()
    factory = sessionmaker(bind=eng, autocommit=False, autoflush=False)

    def _get_db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    yield TestClient(app), factory
    app.dependency_overrides.clear()
    eng.dispose()


def test_duplicate_vehicle_plate_is_409(client, seed):
    body = {"plate_number": "TEST-001", "model": "Other", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0}
    r = client.post("/vehicles", json=body)
    assert r.status_code == 409, r.text
    assert "TEST-001" in r.json()["detail"]


def test_duplicate_driver_licence_is_409(client, seed):
    r = client.post("/drivers", json={"full_name": "Other Driver", "license_number": "TEST-LIC-001"})
    assert r.status_code == 409, r.text
    assert "TEST-LIC-001" in r.json()["detail"]


def test_duplicate_month_plan_is_409(client, seed):
    r = client.post("/month-plans", json={"vehicle_id": seed["vehicle_id"], "driver_id": seed["driver_id"], "year": 2026, "month": 3, "base_address": "Test Base Street 1, Testville", "start_odometer_km": 1, "end_odometer_km": 2})
    assert r.status_code == 409, r.text


def test_duplicates_are_409_even_without_unique_constraints(client_no_uniques):
    """Explicit lookup must fire on its own, not only through IntegrityError."""
    client, factory = client_no_uniques
    d = client.post("/drivers", json={"full_name": "Test Dd", "license_number": "TEST-LIC-001"})
    v = client.post("/vehicles", json={"plate_number": "TEST-001", "model": "Test M", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0})
    assert d.status_code == 200 and v.status_code == 200
    mp = {"vehicle_id": v.json()["id"], "driver_id": d.json()["id"], "year": 2026, "month": 3, "base_address": "Test Base Street 1", "start_odometer_km": 1, "end_odometer_km": 2}
    assert client.post("/month-plans", json=mp).status_code == 200
    r = client.post("/vehicles", json={"plate_number": "TEST-001", "model": "Other", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0})
    assert r.status_code == 409, r.text
    r = client.post("/drivers", json={"full_name": "Other Driver", "license_number": "TEST-LIC-001"})
    assert r.status_code == 409, r.text
    r = client.post("/month-plans", json=mp)
    assert r.status_code == 409, r.text
    s = factory()
    assert s.query(models.Vehicle).count() == 1 and s.query(models.Driver).count() == 1 and s.query(models.MonthPlan).count() == 1
    s.close()


def test_integrity_error_race_is_409(client, seed, monkeypatch):
    """Race: the lookup finds nothing but the commit hits the unique constraint -> still 409 and rolled back."""
    from app import main

    monkeypatch.setattr(main, "_plate_taken", lambda db, plate: False)
    monkeypatch.setattr(main, "_licence_taken", lambda db, lic: False)
    monkeypatch.setattr(main, "_period_taken", lambda db, v, y, m: False)
    assert client.post("/vehicles", json={"plate_number": "TEST-001", "model": "Other", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0}).status_code == 409
    assert client.post("/drivers", json={"full_name": "Other", "license_number": "TEST-LIC-001"}).status_code == 409
    r = client.post("/month-plans", json={"vehicle_id": seed["vehicle_id"], "driver_id": seed["driver_id"], "year": 2026, "month": 3, "base_address": "Test Base Street 1", "start_odometer_km": 1, "end_odometer_km": 2})
    assert r.status_code == 409
    assert client.get("/vehicles").json().__len__() == 1


def test_create_vehicle_with_custom_catalog_still_works(client, seed):
    r = client.post("/vehicles", json={"plate_number": "TEST-NEW", "model": "N", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0, "use_custom_customer_catalog": True})
    assert r.status_code == 200, r.text
    custom = client.get(f"/customers?vehicle_id={r.json()['id']}").json()
    assert len(custom) == 4


def test_cr1_b3_integrity_error_in_the_catalog_step_does_not_claim_a_duplicate_plate(client, seed, monkeypatch, db):
    from sqlalchemy.exc import IntegrityError

    from app import main

    def boom(db_, vehicle):
        raise IntegrityError("stmt", {}, Exception("catalog"))

    monkeypatch.setattr(main, "ensure_vehicle_customer_catalog", boom)
    r = client.post("/vehicles", json={"plate_number": "TEST-NEW", "model": "N", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0, "use_custom_customer_catalog": True})
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert "ŠPZ" not in detail and "TEST-NEW" not in detail and "už existuje" not in detail, detail
    db.expire_all()
    assert db.query(models.Vehicle).filter(models.Vehicle.plate_number == "TEST-NEW").count() == 0


# ---- B1 (0.7.0): update_vehicle / update_driver check the duplicate first, with the same sentence as create ----
def _vehicle_body(plate, model="Second"):
    return {"plate_number": plate, "model": model, "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0}


def _second_vehicle(client):
    r = client.post("/vehicles", json=_vehicle_body("TEST-002"))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_update_vehicle_to_a_taken_plate_is_409_with_the_plate_and_changes_nothing(client, seed):
    other = _second_vehicle(client)
    r = client.put(f"/vehicles/{other}", json=_vehicle_body("TEST-001", model="Changed"))
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Vozidlo so ŠPZ TEST-001 už existuje", r.json()
    rows = {v["id"]: v for v in client.get("/vehicles").json()}
    assert rows[other]["plate_number"] == "TEST-002" and rows[other]["model"] == "Second", rows[other]


def test_update_vehicle_with_its_own_plate_is_not_a_duplicate(client, seed):
    r = client.put(f"/vehicles/{seed['vehicle_id']}", json=_vehicle_body("TEST-001", model="Renamed"))
    assert r.status_code == 200, r.text
    assert r.json()["model"] == "Renamed"


def test_update_driver_to_a_taken_licence_is_409_with_the_licence_and_changes_nothing(client, seed):
    r = client.post("/drivers", json={"full_name": "Second Driver", "license_number": "TEST-LIC-002"})
    other = r.json()["id"]
    r = client.put(f"/drivers/{other}", json={"full_name": "Changed Name", "license_number": "TEST-LIC-001"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Vodič s číslom preukazu TEST-LIC-001 už existuje", r.json()
    rows = {d["id"]: d for d in client.get("/drivers").json()}
    assert rows[other]["license_number"] == "TEST-LIC-002" and rows[other]["full_name"] == "Second Driver", rows[other]


def test_update_driver_with_its_own_licence_is_not_a_duplicate(client, seed):
    r = client.put(f"/drivers/{seed['driver_id']}", json={"full_name": "Renamed Driver", "license_number": "TEST-LIC-001"})
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "Renamed Driver"


def test_update_duplicates_are_409_even_without_unique_constraints(client_no_uniques):
    """The explicit lookup fires on its own, not only through IntegrityError (the live database may lack the indexes)."""
    client, factory = client_no_uniques
    a = client.post("/vehicles", json=_vehicle_body("AAA-1")).json()["id"]
    b = client.post("/vehicles", json=_vehicle_body("BBB-2")).json()["id"]
    r = client.put(f"/vehicles/{b}", json=_vehicle_body("AAA-1"))
    assert r.status_code == 409 and "AAA-1" in r.json()["detail"], r.text
    d1 = client.post("/drivers", json={"full_name": "Driver One", "license_number": "L-1"}).json()["id"]
    d2 = client.post("/drivers", json={"full_name": "Driver Two", "license_number": "L-2"}).json()["id"]
    r = client.put(f"/drivers/{d2}", json={"full_name": "Driver Two", "license_number": "L-1"})
    assert r.status_code == 409 and "L-1" in r.json()["detail"], r.text
    with factory() as s:
        assert s.get(models.Vehicle, b).plate_number == "BBB-2" and s.get(models.Driver, d2).license_number == "L-2"
    assert a and d1
