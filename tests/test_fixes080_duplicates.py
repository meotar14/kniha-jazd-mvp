"""0.8.0 X6: the duplicate guard for plates and licence numbers ignores case and surrounding spaces; the stored value is trimmed."""
import pytest

from app import models

VEH = {"model": "Test M", "expected_consumption_l_per_100km": 5.0, "tank_capacity_l": 40.0}


def _vehicle(client, plate):
    return client.post("/vehicles", json={"plate_number": plate, **VEH})


def _driver(client, lic, name="Test Dd"):
    return client.post("/drivers", json={"full_name": name, "license_number": lic})


@pytest.mark.parametrize("variant", ["test-001", "Test-001", " TEST-001 ", "  test-001"])
def test_vehicle_post_variants_of_a_taken_plate_are_409(client, seed, db, variant):
    r = _vehicle(client, variant)
    assert r.status_code == 409, (variant, r.text)
    assert "už existuje" in r.json()["detail"]
    db.expire_all()
    assert db.query(models.Vehicle).count() == 1


@pytest.mark.parametrize("variant", ["test-lic-001", " TEST-LIC-001 ", "Test-Lic-001"])
def test_driver_post_variants_of_a_taken_licence_are_409(client, seed, db, variant):
    r = _driver(client, variant)
    assert r.status_code == 409, (variant, r.text)
    assert "už existuje" in r.json()["detail"]
    db.expire_all()
    assert db.query(models.Driver).count() == 1


def test_new_values_are_stored_trimmed_but_otherwise_as_typed(client, seed, db):
    v = _vehicle(client, " tt-222bb ")
    d = _driver(client, "  Ab-12 ")
    assert v.status_code == 200 and d.status_code == 200
    assert v.json()["plate_number"] == "tt-222bb"
    db.expire_all()
    assert db.get(models.Vehicle, v.json()["id"]).plate_number == "tt-222bb"
    assert db.get(models.Driver, d.json()["id"]).license_number == "Ab-12"


def test_vehicle_put_to_a_variant_of_another_plate_is_409_and_changes_nothing(client, seed, db):
    other = _vehicle(client, "OTHER-1").json()["id"]
    r = client.put(f"/vehicles/{other}", json={"plate_number": " test-001", **VEH})
    assert r.status_code == 409, r.text
    db.expire_all()
    assert db.get(models.Vehicle, other).plate_number == "OTHER-1"


def test_driver_put_to_a_variant_of_another_licence_is_409_and_changes_nothing(client, seed, db):
    other = _driver(client, "OTHER-L").json()["id"]
    r = client.put(f"/drivers/{other}", json={"full_name": "Test Dd", "license_number": "test-lic-001 "})
    assert r.status_code == 409, r.text
    db.expire_all()
    assert db.get(models.Driver, other).license_number == "OTHER-L"


def test_put_keeping_its_own_value_in_another_case_or_with_spaces_still_works(client, seed, db):
    r = client.put(f"/vehicles/{seed['vehicle_id']}", json={"plate_number": " test-001 ", **VEH})
    assert r.status_code == 200, r.text
    r = client.put(f"/drivers/{seed['driver_id']}", json={"full_name": "Renamed Dd", "license_number": "test-lic-001"})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(models.Vehicle, seed["vehicle_id"]).plate_number == "test-001"
    assert db.get(models.Driver, seed["driver_id"]).license_number == "test-lic-001"


def test_a_legacy_stored_value_with_spaces_or_other_case_is_still_found(client, db):
    db.add(models.Vehicle(plate_number=" OLD-1 ", model="m", expected_consumption_l_per_100km=5, tank_capacity_l=40))
    db.add(models.Driver(full_name="Old", license_number=" Old-L "))
    db.commit()
    assert _vehicle(client, "old-1").status_code == 409
    assert _driver(client, "OLD-L").status_code == 409


def test_whitespace_only_value_is_422_not_stored(client, seed):
    assert _vehicle(client, "    ").status_code == 422
    assert _driver(client, "     ").status_code == 422


def test_unique_constraint_path_still_answers_409(client, seed, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "_plate_taken", lambda db, plate, exclude_id=None: False)
    monkeypatch.setattr(main, "_licence_taken", lambda db, lic, exclude_id=None: False)
    assert _vehicle(client, "TEST-001").status_code == 409
    assert _driver(client, "TEST-LIC-001").status_code == 409


def _legacy_vehicle_pair(db):
    a = models.Vehicle(plate_number="ba123ab", model="m1", expected_consumption_l_per_100km=5, tank_capacity_l=40)
    b = models.Vehicle(plate_number="BA123AB", model="m2", expected_consumption_l_per_100km=5, tank_capacity_l=40)
    db.add_all([a, b])
    db.commit()
    return a.id, b.id


def test_r1_legacy_vehicle_pair_can_still_edit_other_fields_with_the_plate_untouched(client, db):
    a, b = _legacy_vehicle_pair(db)
    for vid, plate in ((a, "ba123ab"), (b, "BA123AB")):
        r = client.put(f"/vehicles/{vid}", json={"plate_number": plate, "model": "Edited", "expected_consumption_l_per_100km": 6.0, "tank_capacity_l": 55.0})
        assert r.status_code == 200, (vid, r.text)
    db.expire_all()
    assert db.get(models.Vehicle, a).tank_capacity_l == 55.0 and db.get(models.Vehicle, b).model == "Edited"


def test_r1_legacy_driver_pair_can_still_edit_other_fields_with_the_licence_untouched(client, db):
    a = models.Driver(full_name="One", license_number="ab-1")
    b = models.Driver(full_name="Two", license_number="AB-1")
    db.add_all([a, b])
    db.commit()
    for d, lic in ((a, "ab-1"), (b, "AB-1")):
        r = client.put(f"/drivers/{d.id}", json={"full_name": "Renamed", "license_number": lic})
        assert r.status_code == 200, r.text


def test_r1_changing_the_plate_or_licence_to_a_colliding_one_is_still_409(client, db):
    a, b = _legacy_vehicle_pair(db)
    third = _vehicle(client, "THIRD-1").json()["id"]
    assert client.put(f"/vehicles/{third}", json={"plate_number": "Ba123aB", **VEH}).status_code == 409
    d1 = _driver(client, "LIC-A").json()["id"]
    _driver(client, "LIC-B")
    assert client.put(f"/drivers/{d1}", json={"full_name": "Test Dd", "license_number": " lic-b "}).status_code == 409
