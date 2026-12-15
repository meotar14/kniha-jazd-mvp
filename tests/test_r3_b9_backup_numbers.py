"""0.8.0 round 3, B9: backup import refuses non-finite numbers (also written as strings) before writing; no SQL in a 400."""
import json

import pytest

from app import models
from helpers import add_manual_trips


def _counts(db):
    db.expire_all()
    return {m.__name__: db.query(m).count() for m in (models.Trip, models.Customer, models.Vehicle, models.Driver, models.MonthPlan, models.Refuel)}


def _import(client, payload: dict, replace: bool):
    return client.post("/backup/import", files={"file": ("b.json", json.dumps(payload).encode(), "application/json")}, data={"replace_existing": "true" if replace else "false"})


@pytest.fixture
def backup(client, seed):
    add_manual_trips(client, seed["plan_id"], 3, km=12.5)
    return json.loads(client.get("/backup/export").text)


VARIANTS = ["Infinity", "-Infinity", "inf", "NaN", "nan", "1e999", "abc", ""]


@pytest.mark.parametrize("replace", [True, False])
@pytest.mark.parametrize("value", VARIANTS)
def test_non_finite_trip_distance_as_string_is_refused_and_db_unchanged(client, db, backup, value, replace):
    backup["trips"][1]["distance_km"] = value
    before = _counts(db)
    r = _import(client, backup, replace)
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "Súbor zálohy: neplatné číslo v sekcii trips, riadok 2, pole distance_km. Nič sa nezmenilo."
    assert _counts(db) == before
    assert client.get("/backup/export").status_code == 200  # the data is still exportable


@pytest.mark.parametrize("section,field", [("vehicles", "tank_capacity_l"), ("customers", "distance_from_base_km"), ("month_plans", "private_km_ratio_percent")])
def test_other_float_columns_are_checked_too(client, db, backup, section, field):
    backup[section][0][field] = "NaN"
    before = _counts(db)
    r = _import(client, backup, True)
    assert r.status_code == 400 and f"sekcii {section}, riadok 1, pole {field}" in r.json()["detail"]
    assert _counts(db) == before


def test_refuel_columns_are_checked(client, db, seed):
    client.post("/refuels", json={"month_plan_id": seed["plan_id"], "refuel_date": "2026-03-05", "liters": 10.0, "total_price_eur": 12.0})
    b = json.loads(client.get("/backup/export").text)
    b["refuels"][0]["total_price_eur"] = "inf"
    assert "sekcii refuels, riadok 1, pole total_price_eur" in _import(client, b, True).json()["detail"]


def test_no_sql_text_in_any_import_400(client, db, backup):
    del backup["trips"][0]["distance_km"]  # a broken file reaches the database layer / a KeyError
    r = _import(client, backup, True)
    assert r.status_code == 400
    low = r.text.lower()
    for word in ("insert", "select", "sqlalchemy", "integrityerror", "not null", "[sql"):
        assert word not in low, r.text
    assert "Nič sa nezmenilo" in r.json()["detail"]


def test_numbers_as_numeric_strings_still_import_as_floats(client, db, backup):
    backup["trips"][0]["distance_km"] = "7.5"
    r = _import(client, backup, True)
    assert r.status_code == 200, r.text
    db.expire_all()
    assert 7.5 in [t.distance_km for t in db.query(models.Trip).all()]


def test_valid_backup_round_trips(client, db, backup):
    before = _counts(db)
    assert _import(client, backup, True).status_code == 200
    assert _counts(db) == before
    assert _import(client, backup, False).status_code == 200


def test_export_409_names_table_and_row_id(client, seed, db):
    t = db.query(models.Customer).first()
    t.distance_from_base_km = float("inf")
    db.commit()
    r = client.get("/backup/export")
    assert r.status_code == 409
    assert f"tabuľka customers, id {t.id}, pole distance_from_base_km" in r.json()["detail"]
