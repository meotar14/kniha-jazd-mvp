"""Backup JSON export/import: roundtrip, regression tests for the fixed bugs B1, B2 and B8, and merge-import guards."""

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

def test_b1_partial_file_with_replace_and_all_sections_is_rejected_and_changes_nothing(client, seed, db):
    """B1 fix: a full restore needs the 7 core sections in the file; otherwise 400 and the database is untouched."""
    _populate(client, seed)
    # Detach the default driver so that the full-restore delete order (B3, release 2) cannot interfere.
    db.execute(text("UPDATE vehicles SET default_driver_id = NULL"))
    db.commit()
    vehicles_only = _export(client, ["vehicles"])
    before = table_counts(db)
    precondition(before["drivers"] == 1 and before["customers"] == 4 and before["month_plans"] == 1 and before["trips"] >= 4 and before["refuels"] == 1, f"seed incomplete: {before}")

    r = client.post("/backup/import", files=backup_file(vehicles_only), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 400, f"OBSERVED status {r.status_code} {r.text}; counts before={before} after={table_counts(db)}"
    detail = r.json()["detail"]
    for name in ["settings", "drivers", "customers", "month_plans", "trips", "refuels"]:
        assert name in detail, detail
    assert "holidays" not in detail and "vehicles" not in detail, detail
    assert table_counts(db) == before
    assert db.query(models.AppSettings).one().company_name == "Test Company"


@pytest.mark.parametrize("body", [b"[]", b"[1, 2]", b'"text"', b"42", b"null"])
def test_b1_non_dict_json_body_is_400(client, seed, db, body):
    before = table_counts(db)
    r = client.post("/backup/import", files={"file": ("backup.json", body, "application/json")}, data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 400, r.text
    assert table_counts(db) == before


def test_b1_meta_not_a_dict_is_400(client, seed, db):
    before = table_counts(db)
    r = client.post("/backup/import", files=backup_file({"meta": "x", "vehicles": []}), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 400, r.text
    assert table_counts(db) == before


def test_b1_full_backup_without_holidays_still_restores(client, seed, db):
    """Older backups lack 'holidays': that section is exempt from the completeness check."""
    _populate(client, seed)
    payload = _export(client)
    payload.pop("holidays")
    payload["meta"]["sections"] = [s for s in payload["meta"]["sections"] if s != "holidays"]
    db.execute(text("UPDATE vehicles SET default_driver_id = NULL"))
    payload["vehicles"][0]["default_driver_id"] = None
    db.commit()
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "replace_all"
    assert table_counts(db)["drivers"] == 1 and table_counts(db)["trips"] == len(payload["trips"])


def test_b1_partial_file_with_replace_and_partial_sections_still_merges_selected(client, seed, db):
    """Unchanged behaviour: replace on with only some sections ticked is replace_selected, not a full restore."""
    _populate(client, seed)
    vehicles_only = _export(client, ["vehicles"])
    before = table_counts(db)
    r = client.post("/backup/import", files=backup_file(vehicles_only), data={"replace_existing": "true", "sections": ["vehicles"]})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "replace_selected"
    assert table_counts(db) == before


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
    assert settings_row.company_ico == "00000000", observed
    body = r.json()
    assert body["sections_applied"] == ["vehicles"], body
    assert body["sections_skipped"] == ["settings", "drivers"], body
    assert body["sections"] == ["settings", "drivers", "vehicles"], body


def test_b2_present_sections_are_still_applied_in_merge(client, seed, db):
    """Guard only acts on absent sections: a present settings section is written, a present drivers section maps default drivers."""
    payload = _export(client, ["settings", "drivers", "vehicles"])
    payload["settings"]["company_name"] = "Test Company Renamed"
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["settings", "drivers", "vehicles"]})
    assert r.status_code == 200, r.text
    assert r.json()["sections_applied"] == ["settings", "drivers", "vehicles"] and r.json()["sections_skipped"] == []
    db.expire_all()
    assert db.query(models.AppSettings).one().company_name == "Test Company Renamed"
    assert db.query(models.Vehicle).one().default_driver_id == seed["driver_id"]


def test_b2_absent_sections_leave_other_tables_alone_in_replace_selected(client, seed, db):
    """Replace-selected with ticked-but-absent trips/refuels must not delete anything (reasoning for not intersecting sections)."""
    _populate(client, seed)
    vehicles_only = _export(client, ["vehicles"])
    before = table_counts(db)
    r = client.post("/backup/import", files=backup_file(vehicles_only), data={"replace_existing": "true", "sections": ["vehicles", "trips", "refuels", "drivers"]})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "replace_selected"
    assert r.json()["sections_skipped"] == ["drivers", "trips", "refuels"]
    assert table_counts(db) == before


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
    # Release 2 (item 15): every month tab is renamed for the exported year, in template order.
    assert wb.sheetnames == [f"{m:02d}_2027" for m in range(1, 13)], wb.sheetnames
    assert wb["03_2027"]["J4"].value == 2027 and wb["03_2027"]["J3"].value == "Marec"


def test_fix9_vehicle_scoped_customer_with_absent_vehicles_does_not_touch_global_customer(client, seed, db):
    """vehicles ticked but absent from the file: a customer that references a file vehicle id is skipped,
    it must not overwrite the global customer with the same name and address."""
    payload = _export(client, ["customers"])
    alpha = next(c for c in payload["customers"] if c["name"] == "Customer Alpha")
    alpha["vehicle_id"] = 777  # id of a vehicle in another database
    alpha["distance_from_base_km"] = 999.0
    alpha["active_for_generation"] = False
    before = [(c.id, c.name, c.address, c.distance_from_base_km, c.active_for_generation, c.vehicle_id, c.updated_at) for c in db.query(models.Customer).order_by(models.Customer.id)]

    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["vehicles", "customers"]})
    assert r.status_code == 200, r.text
    body = r.json()
    db.expire_all()
    after = [(c.id, c.name, c.address, c.distance_from_base_km, c.active_for_generation, c.vehicle_id, c.updated_at) for c in db.query(models.Customer).order_by(models.Customer.id)]
    assert after == before, f"OBSERVED global customer rewritten: {after[0]}"
    assert body["sections_applied"] == ["customers"] and body["sections_skipped"] == ["vehicles"], body
    assert body["skipped_dependents"]["customers"] == 1, body


def _customer_rows(db):
    db.expire_all()
    return [(c.id, c.name, c.address, c.distance_from_base_km, c.active_for_generation, c.vehicle_id, c.updated_at) for c in db.query(models.Customer).order_by(models.Customer.id)]


def _unmappable_payload(client, vehicles):
    payload = _export(client, ["customers"])
    alpha = next(c for c in payload["customers"] if c["name"] == "Customer Alpha")
    alpha["vehicle_id"] = 777  # an id that is not in the file's vehicles and not in this database
    alpha["distance_from_base_km"] = 999.0
    if vehicles is not None:
        payload["vehicles"] = vehicles
    return payload


def _assert_skipped_not_applied(client, db, payload, sections):
    before = _customer_rows(db)
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": sections})
    assert r.status_code == 200, r.text
    after = _customer_rows(db)
    assert after == before, f"OBSERVED global customer rewritten: {after[0]}"
    assert r.json()["skipped_dependents"]["customers"] == 1, r.json()


def test_fix9b_vehicles_ticked_and_present_but_empty(client, seed, db):
    _assert_skipped_not_applied(client, db, _unmappable_payload(client, []), ["vehicles", "customers"])


def test_fix9b_vehicle_id_not_in_the_files_vehicles_list(client, seed, db):
    vehicles = _export(client, ["vehicles"])["vehicles"]
    _assert_skipped_not_applied(client, db, _unmappable_payload(client, vehicles), ["vehicles", "customers"])


def test_fix9b_vehicles_not_ticked_and_file_vehicle_id_unknown_here(client, seed, db):
    _assert_skipped_not_applied(client, db, _unmappable_payload(client, None), ["customers"])


def test_fix9_customers_with_mappable_or_null_vehicle_are_applied(client, seed, db):
    """Mapped path: a customer scoped to a real vehicle (and a global one) are both updated; nothing is skipped."""
    scoped = models.Customer(name="Customer Alpha", address="Customer Alpha Street 1, Testville", distance_from_base_km=10.0, vehicle_id=seed["vehicle_id"])
    db.add(scoped)
    db.commit()
    scoped_id = scoped.id
    payload = _export(client, ["vehicles", "customers"])
    for c in payload["customers"]:
        if c["id"] == scoped_id:
            assert c["vehicle_id"] == seed["vehicle_id"]
            c["distance_from_base_km"] = 12.0
        elif c["name"] == "Customer Alpha":
            assert c["vehicle_id"] is None
            c["distance_from_base_km"] = 11.0
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["vehicles", "customers"]})
    assert r.status_code == 200, r.text
    assert r.json()["skipped_dependents"] == {"customers": 0, "month_plans": 0, "trips": 0, "refuels": 0}
    db.expire_all()
    assert db.get(models.Customer, scoped_id).distance_from_base_km == 12.0
    assert db.get(models.Customer, seed["customer_ids"][0]).distance_from_base_km == 11.0


def _trip_customer_setup(client, db, seed):
    r = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-02", "customer_id": seed["customer_ids"][1], "start_address": "Test Start", "end_address": "Test End", "distance_km": 5.0, "note": "linked"})
    assert r.status_code == 200, r.text
    return _export(client, ["trips"])


def test_fix9b_merge_keeps_customer_link_of_existing_trip_when_customers_section_absent(client, seed, db):
    payload = _trip_customer_setup(client, db, seed)
    trip = db.query(models.Trip).filter(models.Trip.note == "linked").one()
    assert trip.customer_id == seed["customer_ids"][1]
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["customers", "trips"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.query(models.Trip).filter(models.Trip.note == "linked").one().customer_id == seed["customer_ids"][1], "OBSERVED customer link lost"


def test_fix9b_trips_and_refuels_with_unmappable_plan_are_counted_as_skipped(client, seed, db):
    _populate(client, seed)
    payload = _export(client, ["trips", "refuels"])
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["month_plans", "trips", "refuels"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["skipped_dependents"]["trips"] == len(payload["trips"]) and body["skipped_dependents"]["refuels"] == 1, body


def test_full_restore_from_backup_without_holidays_keeps_the_existing_holidays(client, seed, db):
    """Release 2 (flipped, was ..._currently_empties_the_holidays_table): the holidays section is exempt from the
    completeness check because older backups lack it, so a full restore must not delete holidays the file never mentions."""
    _populate(client, seed)
    db.execute(text("UPDATE vehicles SET default_driver_id = NULL"))
    db.commit()
    payload = _export(client)
    payload.pop("holidays")
    precondition(table_counts(db)["holidays"] == 15, "holidays not seeded")
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200 and r.json()["mode"] == "replace_all", r.text
    assert table_counts(db)["holidays"] == 15


def test_full_restore_with_holidays_in_the_file_still_replaces_them(client, seed, db):
    _populate(client, seed)
    payload = _export(client)
    payload["holidays"] = payload["holidays"][:2]
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200, r.text
    assert table_counts(db)["holidays"] == 2


def test_b3_full_restore_on_the_same_database_with_a_default_driver_set(client, seed, db):
    """B3: vehicles must be deleted before drivers, else FK ON fails (vehicles.default_driver_id -> drivers)."""
    _populate(client, seed)
    precondition(db.query(models.Vehicle).one().default_driver_id == seed["driver_id"], "default driver not set")
    payload = _export(client)
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "replace_all"
    db.expire_all()
    assert db.query(models.Vehicle).one().default_driver_id == seed["driver_id"]
    assert _export(client) == payload


# ---- release 2, item 6: settings guard, counts, replace-selected links -------------------------------------------

@pytest.mark.parametrize("empty", [None, {}])
def test_6a_merge_with_null_or_empty_settings_keeps_the_stored_settings(client, seed, db, empty):
    payload = _export(client, ["settings", "vehicles"])
    payload["settings"] = empty
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["settings", "vehicles"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    row = db.query(models.AppSettings).one()
    assert (row.company_name, row.company_ico, row.company_base_address) == ("Test Company", "00000000", "Test Base Street 1, Testville")
    assert "settings" in r.json()["sections_skipped"] and "settings" not in r.json()["sections_applied"], r.json()


@pytest.mark.parametrize("empty", [None, {}])
def test_6a_full_restore_with_null_or_empty_settings_keeps_the_stored_settings(client, seed, db, empty):
    _populate(client, seed)
    payload = _export(client)
    payload["settings"] = empty
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200 and r.json()["mode"] == "replace_all", r.text
    db.expire_all()
    row = db.query(models.AppSettings).one()
    assert (row.company_name, row.company_ico, row.company_base_address) == ("Test Company", "00000000", "Test Base Street 1, Testville")


def test_6a_non_empty_settings_are_still_applied_in_full_restore(client, seed, db):
    payload = _export(client)
    payload["settings"]["company_name"] = "Test Company Two"
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.query(models.AppSettings).one().company_name == "Test Company Two"


def test_6c_counts_do_not_include_customers_skipped_as_dependents(client, seed, db):
    payload = _unmappable_payload(client, None)  # one of the four customers references an unknown vehicle
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["customers"]})
    body = r.json()
    assert body["skipped_dependents"]["customers"] == 1, body
    assert body["customers"] == 3, body


def test_6c_counts_do_not_include_month_plans_skipped_as_dependents(client, seed, db):
    payload = _export(client, ["month_plans"])
    payload["month_plans"][0]["vehicle_id"] = 777
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["month_plans"]})
    body = r.json()
    assert body["skipped_dependents"]["month_plans"] == 1, body
    assert body["month_plans"] == 0, body


def test_6d_replace_selected_trip_with_unmappable_customer_keeps_the_stored_customer_link(client, seed, db):
    """Release 2 (flipped, was ..._currently_lose_the_customer_link): same rule as merge mode."""
    payload = _trip_customer_setup(client, db, seed)
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ["customers", "trips"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.query(models.Trip).filter(models.Trip.note == "linked").one().customer_id == seed["customer_ids"][1]


def test_6d_replace_selected_trip_with_a_mappable_customer_takes_the_files_link(client, seed, db):
    payload = _trip_customer_setup(client, db, seed)
    payload["trips"][0]["customer_id"] = seed["customer_ids"][2]
    payload["customers"] = _export(client, ["customers"])["customers"]
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ["customers", "trips"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.query(models.Trip).filter(models.Trip.note == "linked").one().customer_id == seed["customer_ids"][2]


def test_6e_replace_selected_skipped_customer_changes_nothing_and_keeps_the_customer_count(client, seed, db):
    payload = _unmappable_payload(client, [])
    before = _customer_rows(db)
    count_before = table_counts(db)["customers"]
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ["vehicles", "customers"]})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "replace_selected" and r.json()["skipped_dependents"]["customers"] == 1, r.json()
    assert _customer_rows(db) == before
    assert table_counts(db)["customers"] == count_before == 4


# ---- release 2, correction round 1 ----------------------------------------------------------------------------------

@pytest.mark.parametrize("file_order", ["mappable_first", "unmappable_first"])
def test_cr1_b1_identical_stored_trips_each_consume_their_own_link(client, seed, db, file_order):
    a, b, c = seed["customer_ids"][0], seed["customer_ids"][1], seed["customer_ids"][2]
    for cust in (a, b):
        r = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-02", "customer_id": cust, "start_address": "Test Start", "end_address": "Test End", "distance_km": 5.0, "note": "same"})
        assert r.status_code == 200, r.text
    payload = _export(client, ["trips"])
    payload["customers"] = [x for x in _export(client, ["customers"])["customers"] if x["id"] == c]
    t1, t2 = payload["trips"][0], payload["trips"][1]
    t1["customer_id"] = c       # mappable
    t2["customer_id"] = 99999   # unmappable
    payload["trips"] = [t1, t2] if file_order == "mappable_first" else [t2, t1]
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ["customers", "trips"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    got = [t.customer_id for t in db.query(models.Trip).filter(models.Trip.note == "same").order_by(models.Trip.id)]
    assert got == ([c, b] if file_order == "mappable_first" else [a, c]), got


def test_cr1_b4_partial_settings_in_merge_change_only_the_present_keys(client, seed, db):
    payload = _export(client, ["settings", "vehicles"])
    payload["settings"] = {"company_name": "Test Company Partial"}
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["settings", "vehicles"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    row = db.query(models.AppSettings).one()
    assert (row.company_name, row.company_ico, row.company_base_address) == ("Test Company Partial", "00000000", "Test Base Street 1, Testville")


def test_cr1_b4_partial_settings_in_full_restore_change_only_the_present_keys(client, seed, db):
    _populate(client, seed)
    payload = _export(client)
    payload["settings"] = {"company_ico": "11111111"}
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200 and r.json()["mode"] == "replace_all", r.text
    db.expire_all()
    row = db.query(models.AppSettings).one()
    assert (row.company_name, row.company_ico, row.company_base_address) == ("Test Company", "11111111", "Test Base Street 1, Testville")
