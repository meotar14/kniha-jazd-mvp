"""Characterization of the legal outputs: CSV and xlsx. Manual trips only, so values do not depend on the generator."""
import csv
import io

from helpers import add_manual_trips, assert_matches_golden, dump_workbook, load_xlsx

CSV_HEADER = ["Meno vodiča", "ŠPZ", "Dátum cesty", "Km na začiatku", "Km na konci", "Účel cesty", "Štartová adresa", "Cieľová adresa", "Vzdialenosť (km)"]


def test_csv_export_golden(client, seed):
    add_manual_trips(client, seed["plan_id"], 3, km=12.5)
    r = client.get(f"/month-plans/{seed['plan_id']}/trips.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == CSV_HEADER
    assert len(rows) == 4
    assert rows[1] == ["Test Driver", "TEST-001", "01.03.2026", "10000.0", "10012.5", "Test trip 1", "Test Base Street 1, Testville", "Test Destination 1, Testville", "12.5"]
    assert rows[3][3:5] == ["10025.0", "10037.5"]


def test_csv_export_private_rows_hide_addresses(client, seed):
    client.post(f"/month-plans/{seed['plan_id']}/generate", json={"private_km_enabled": True, "private_km_ratio_percent": 10.0})
    rows = list(csv.reader(io.StringIO(client.get(f"/month-plans/{seed['plan_id']}/trips.csv").text)))[1:]
    private = [r for r in rows if r[5] == "Súkromná jazda"]
    assert private and all(r[6] == "" and r[7] == "" for r in private)


def test_xlsx_export_cells_at_fixed_positions(client, seed):
    add_manual_trips(client, seed["plan_id"], 3, km=12.5)
    r = client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = load_xlsx(r)
    assert wb.sheetnames == [f"{m:02d}_2026" for m in range(1, 13)]
    ws = wb["03_2026"]
    assert ws["D2"].value == "Test Driver"
    assert ws["J2"].value == "Test Company"
    assert ws["A3"].value == "ŠPZ : TEST-001"
    assert ws["A4"].value == "Značka vozidla: Test Car"
    assert ws["E4"].value == 6
    assert ws["J3"].value == "Marec"
    assert ws["J4"].value == 2026
    assert [ws.cell(row=7, column=c).value for c in range(1, 12)] == [
        1, "01.03.2026", "Test Base Street 1, Testville", "Test Destination 1, Testville", None, None, 10000, 10012.5, 12.5, "Test Driver", "Test trip 1",
    ]
    assert ws["A9"].value == 3 and ws["G9"].value == 10025.0 and ws["H9"].value == 10037.5
    assert ws["A10"].value is None
    # Summary block for <= 34 rows: row 41 total, 42..44 odometer block.
    assert ws["I41"].value == 37.5
    assert ws["D42"].value == 10000
    assert ws["D43"].value == 10600
    assert ws["D44"].value == 600


def test_xlsx_export_other_months_untouched(client, seed):
    add_manual_trips(client, seed["plan_id"], 2)
    wb = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))
    assert wb["04_2026"]["D2"].value != "Test Driver"
    assert wb["04_2026"]["A7"].value is None


def test_xlsx_2026_golden_whole_workbook_3_rows(client, seed):
    """Whole workbook (all sheets, every non-empty cell, merged ranges) recorded from the step-1 code (release 1 start)."""
    add_manual_trips(client, seed["plan_id"], 3, km=12.5)
    assert_matches_golden("xlsx_2026_3_rows", dump_workbook(load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))))


def test_xlsx_2026_golden_whole_workbook_34_rows(client, seed):
    add_manual_trips(client, seed["plan_id"], 34, km=10.0)
    assert_matches_golden("xlsx_2026_34_rows", dump_workbook(load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))))


def test_item15_2027_full_export_has_twelve_tabs_named_for_2027(client, seed):
    r = client.post(
        "/month-plans",
        json={"vehicle_id": seed["vehicle_id"], "driver_id": seed["driver_id"], "year": 2027, "month": 5, "base_address": "Test Base Street 1, Testville", "start_odometer_km": 20000, "end_odometer_km": 20100},
    )
    assert r.status_code == 200, r.text
    plan_id = r.json()["id"]
    for url in (f"/month-plans/{plan_id}/trips.xlsx", f"/month-plans/{plan_id}/full-export.xlsx"):
        resp = client.get(url)
        assert resp.status_code == 200, (url, resp.status_code)
        names = load_xlsx(resp).sheetnames
        assert [n for n in names if n[:2].isdigit()] == [f"{m:02d}_2027" for m in range(1, 13)], (url, names)
        assert not [n for n in names if n.endswith("_2026")], names


def test_item15_2026_export_keeps_the_template_tab_names(client, seed):
    names = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx")).sheetnames
    assert names == [f"{m:02d}_2026" for m in range(1, 13)]


def test_item15_retitle_never_overwrites_or_drops_a_sheet():
    from openpyxl import Workbook

    from app.exports import _retitle_month_sheets

    wb = Workbook()
    wb.active.title = "01_2026"
    wb.create_sheet("02_2026")
    wb.create_sheet("01_2027")  # collision for 01_2026 -> 01_2027
    wb.create_sheet("Notes")
    wb["01_2027"]["A1"] = "keep me"
    _retitle_month_sheets(wb, 2027)
    assert wb.sheetnames == ["01_2026", "02_2027", "01_2027", "Notes"]
    assert wb["01_2027"]["A1"].value == "keep me"


def test_month_names_have_diacritics_in_api_and_export(client, seed, db):
    from app import models

    plan = db.get(models.MonthPlan, seed["plan_id"])
    plan.month = 5
    db.commit()
    add_manual_trips(client, seed["plan_id"], 1, month=5)
    assert [p["month_name"] for p in client.get("/month-plans").json()] == ["máj"]
    wb = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))
    assert wb["05_2026"]["J3"].value == "Máj"


def test_old_and_new_generated_notes_give_the_same_purpose_label(seed):
    from datetime import date

    from app import models
    from app.exports import trip_purpose_label

    def trip(note, private=False, customer=None):
        return models.Trip(month_plan_id=seed["plan_id"], trip_date=date(2026, 3, 1), start_address="A", end_address="B",
                           distance_km=1.0, generated=True, is_private=private, customer=customer, note=note)

    customer = models.Customer(name="Zákazník X", address="Y", distance_from_base_km=1.0)
    old = trip("Automaticky generovana jazda", customer=customer)
    new = trip("Automaticky generovaná jazda", customer=customer)
    english = trip("auto-generated", customer=customer)
    assert trip_purpose_label(old) == trip_purpose_label(new) == trip_purpose_label(english) == "Cesta k zákazníkovi: Zákazník X"
    assert trip_purpose_label(trip("Sukromna jazda", private=True)) == trip_purpose_label(trip("Súkromná jazda", private=True)) == "Súkromná jazda"
    assert trip_purpose_label(trip("Automaticky generovana jazda")) == trip_purpose_label(trip("Automaticky generovaná jazda")) == "Služobná cesta"


def test_fresh_generation_writes_the_notes_with_diacritics(client, seed, db):
    from app import models

    client.post(f"/month-plans/{seed['plan_id']}/generate", json={"private_km_enabled": True, "private_km_ratio_percent": 10.0})
    notes = {t.note for t in db.query(models.Trip).filter(models.Trip.generated.is_(True)).all()}
    assert "Automaticky generovaná jazda" in notes and "Súkromná jazda" in notes
    assert not notes & {"Automaticky generovana jazda", "Sukromna jazda"}
