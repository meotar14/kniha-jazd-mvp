"""Backup JSON export then import roundtrip, plus the three known-bug tests (xfail strict) on unchanged code."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.main import app
from conftest import precondition
from helpers import add_manual_trips, backup_file, load_xlsx, table_counts

ALL_SECTIONS = ["settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays"]


def _populate(client, seed):
    add_manual_trips(client, seed["plan_id"], 4, km=15.0)
    r = client.post(
        "/refuels",
        json={"month_plan_id": seed["plan_id"], "refuel_date": "2026-03-10", "liters": 30.5, "odometer_km": 10050, "total_price_eur": 45.7, "location_city": "Testville"},
    )
    assert r.status_code == 200, r.text
    client.post(f"/month-plans/{seed['plan_id']}/generate")  # also inserts the 2026 holidays
    assert client.get("/holidays", params={"year": 2026}).status_code == 200


def _export(client, sections=None) -> dict:
    r = client.get("/backup/export", params={"sections": sections or ALL_SECTIONS})
    assert r.status_code == 200
    payload = r.json()
    payload.pop("exported_at")
    return payload


def test_backup_export_has_all_sections(client, seed):
    _populate(client, seed)
    payload = _export(client)
    assert payload["app"] == "kniha-jazd-mvp"
    assert payload["meta"]["sections"] == ALL_SECTIONS
    assert len(payload["drivers"]) == 1 and len(payload["vehicles"]) == 1 and len(payload["customers"]) == 4
    assert len(payload["month_plans"]) == 1 and len(payload["refuels"]) == 1
    assert len(payload["trips"]) >= 4 and len(payload["holidays"]) == 15
    assert payload["settings"]["company_name"] == "Test Company"


def test_backup_roundtrip_into_empty_database(client, seed, fk_mode):
    _populate(client, seed)
    payload = _export(client)

    other = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=other)
    other_factory = sessionmaker(bind=other, autocommit=False, autoflush=False)

    def _override():
        s = other_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override
    try:
        r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
        assert r.status_code == 200, r.text
        assert r.json()["mode"] == "replace_all"
        assert _export(client) == payload
    finally:
        other.dispose()


def test_backup_merge_roundtrip_is_idempotent(client, seed):
    _populate(client, seed)
    payload = _export(client)
    before_ids = {k: [x["id"] for x in v] for k, v in payload.items() if isinstance(v, list)}
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ALL_SECTIONS})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "merge"
    again = _export(client)
    assert {k: [x["id"] for x in v] for k, v in again.items() if isinstance(v, list)} == before_ids


def test_backup_import_rejects_non_json_and_missing_sections(client, seed):
    r = client.post("/backup/import", files={"file": ("backup.txt", b"{}", "text/plain")})
    assert r.status_code == 400
    r = client.post("/backup/import", files=backup_file({"vehicles": []}), data={"sections": ["drivers"]})
    assert r.status_code == 400


# --------------------------------------------------------------------------------------------
# Known bugs on UNCHANGED code. strict xfail: when the bug is fixed the test XPASSes and fails
# the suite, which forces removing the marker. raises=AssertionError: a crash (HTTP 500, SQL
# error, import error) is a real failure, never a "reproduced bug". Preconditions use
# conftest.precondition (pytest.fail), which is not an AssertionError, for the same reason.
# --------------------------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B1: POST /backup/import with replace on and all 8 sections ticked takes the full-restore path and deletes every table, restoring only what the file contains")
def test_b1_vehicles_only_file_with_replace_and_all_sections_keeps_other_tables(client, seed, db):
    _populate(client, seed)
    # Detach the default driver so the full-restore delete order (drivers before vehicles) cannot trip a FK
    # when foreign keys are ON; that separate problem (B3) would otherwise mask B1 with a 400.
    db.execute(text("UPDATE vehicles SET default_driver_id = NULL"))
    db.commit()
    vehicles_only = _export(client, ["vehicles"])
    before = table_counts(db)
    precondition(before["drivers"] == 1 and before["customers"] == 4 and before["month_plans"] == 1 and before["trips"] >= 4 and before["refuels"] == 1, f"seed incomplete: {before}")

    r = client.post("/backup/import", files=backup_file(vehicles_only), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    precondition(r.status_code == 200, f"import returned {r.status_code}: {r.text}")
    after = table_counts(db)
    precondition(after["vehicles"] == 1 and r.json()["mode"] == "replace_all", f"the file's own section was not restored: {after} {r.json()}")

    # The property the bug violates: tables absent from the file must survive.
    untouched = ["drivers", "customers", "month_plans", "trips", "refuels"]
    assert {k: after[k] for k in untouched} == {k: before[k] for k in untouched}, f"OBSERVED row counts before={before} after={after} company_name={db.query(models.AppSettings).one().company_name!r}"
    assert db.query(models.AppSettings).one().company_name == "Test Company", f"OBSERVED settings wiped, counts before={before} after={after}"


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B2: merge mode with a ticked but absent section blanks settings and clears vehicle default drivers")
def test_b2_merge_with_ticked_but_absent_sections_keeps_settings_and_default_driver(client, seed, db):
    vehicles_only = _export(client, ["vehicles"])
    vehicles_only["vehicles"][0]["model"] = "Test Car Updated"
    precondition(vehicles_only["vehicles"][0]["default_driver_id"] == seed["driver_id"], "export lacks default driver")
    assert db.query(models.AppSettings).one().company_name == "Test Company"

    r = client.post(
        "/backup/import",
        files=backup_file(vehicles_only),
        data={"replace_existing": "false", "sections": ["settings", "drivers", "vehicles"]},
    )
    precondition(r.status_code == 200, f"import returned {r.status_code}: {r.text}")
    precondition(r.json()["mode"] == "merge" and r.json()["vehicles"] == 1, f"unexpected result {r.json()}")
    db.expire_all()
    vehicle = db.query(models.Vehicle).one()
    precondition(vehicle.model == "Test Car Updated", "the file's own section (vehicles) was not applied")

    settings_row = db.query(models.AppSettings).one()
    observed = f"OBSERVED company_name={settings_row.company_name!r} company_ico={settings_row.company_ico!r} default_driver_id={vehicle.default_driver_id!r}"
    assert settings_row.company_name == "Test Company", observed
    assert vehicle.default_driver_id == seed["driver_id"], observed


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B8: a 2027 xlsx export puts 2027 data on tabs titled MM_2026 (template fallback); tab names are not renamed")
def test_b8_year_2027_export_has_2027_sheet_titles(client, seed):
    r = client.post(
        "/month-plans",
        json={"vehicle_id": seed["vehicle_id"], "driver_id": seed["driver_id"], "year": 2027, "month": 3, "base_address": "Test Base Street 1, Testville", "start_odometer_km": 20000, "end_odometer_km": 20100},
    )
    precondition(r.status_code == 200, f"plan create returned {r.status_code}: {r.text}")
    plan_id = r.json()["id"]
    add_manual_trips(client, plan_id, 2, km=10.0, year=2027, month=3)
    r = client.get(f"/month-plans/{plan_id}/trips.xlsx")
    precondition(r.status_code == 200, f"xlsx returned {r.status_code}")
    wb = load_xlsx(r)
    precondition(any(wb[name]["J4"].value == 2027 and wb[name]["A7"].value == 1 for name in wb.sheetnames), "2027 data not found on any sheet")

    assert "03_2027" in wb.sheetnames, f"OBSERVED sheet titles={wb.sheetnames}"
    assert not [n for n in wb.sheetnames if wb[n]["J4"].value == 2027 and n.endswith("_2026")], f"OBSERVED 2027 data on tabs {[n for n in wb.sheetnames if wb[n]['J4'].value == 2027]}"
