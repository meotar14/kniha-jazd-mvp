"""xlsx export with more than 34 trip rows (template capacity): trip cells intact, summary block present, merged ranges moved with it."""
from datetime import date

import pytest
from openpyxl import load_workbook

from app import models
from app.exports import TRIPS_TEMPLATE_XLSX
from helpers import load_xlsx

BASE_CAPACITY = 34
SUMMARY_ROW = 41
ROW_COUNTS = [34, 35, 36, 44, 45, 68, 90]


def _template_merged() -> set[str]:
    ws = load_workbook(TRIPS_TEMPLATE_XLSX)["03_2026"]
    return {str(r) for r in ws.merged_cells.ranges}


def _shifted(extra: int) -> set[str]:
    out = set()
    for rng in load_workbook(TRIPS_TEMPLATE_XLSX)["03_2026"].merged_cells.ranges:
        if rng.min_row >= SUMMARY_ROW:
            rng.shift(row_shift=extra)
        out.add(str(rng))
    return out


def _make_trips(db, seed, count: int, private: bool) -> None:
    plan = db.get(models.MonthPlan, seed["plan_id"])
    plan.end_odometer_km = plan.start_odometer_km + 10 * count
    for i in range(count):
        is_private = private and i % 2 == 1
        db.add(
            models.Trip(
                month_plan_id=plan.id,
                trip_date=date(2026, 3, (i % 28) + 1),
                start_address="Test Base Street 1, Testville",
                end_address=f"Test Destination {i + 1}, Testville",
                distance_km=10.0,
                generated=False,
                is_private=is_private,
                note=f"Test trip {i + 1}",
            )
        )
    db.commit()


@pytest.mark.parametrize("private", [False, True], ids=["private_off", "private_on"])
@pytest.mark.parametrize("count", ROW_COUNTS)
def test_xlsx_export_over_template_capacity_keeps_trips_summary_and_merges(client, seed, db, count, private):
    _make_trips(db, seed, count, private)
    r = client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx")
    assert r.status_code == 200
    ws = load_xlsx(r)["03_2026"]
    extra = max(0, count - BASE_CAPACITY)

    # every trip row: numbering, odometer start / end and km present and consistent
    for i in range(1, count + 1):
        row = 6 + i
        assert ws.cell(row=row, column=1).value == i, f"row {row}"
        assert ws.cell(row=row, column=7).value == 10000 + 10 * (i - 1), f"G{row}"
        assert ws.cell(row=row, column=8).value == 10000 + 10 * i, f"H{row}"
        assert ws.cell(row=row, column=9).value == 10.0, f"I{row}"
        assert ws.cell(row=row, column=10).value == "Test Driver", f"J{row}"
        assert ws.cell(row=row, column=11).value, f"K{row}"

    # rows are sorted by date, so check privacy by count: private rows show no addresses, the others do
    blank_address_rows = sum(1 for i in range(1, count + 1) if not ws.cell(row=6 + i, column=3).value and not ws.cell(row=6 + i, column=4).value)
    assert blank_address_rows == (count // 2 if private else 0)

    # summary block directly under the last trip row
    s = SUMMARY_ROW + extra
    assert 6 + count < s
    assert ws.cell(row=s, column=2).value == "Súhrn :"
    assert ws.cell(row=s, column=9).value == 10.0 * count
    assert ws.cell(row=s + 1, column=2).value == "Počiatočný stav km:"
    assert ws.cell(row=s + 2, column=2).value == "Konečný stav km:"
    assert ws.cell(row=s + 3, column=2).value == "Prejdené km :"
    assert ws.cell(row=s + 1, column=4).value == 10000
    assert ws.cell(row=s + 2, column=4).value == 10000 + 10 * count
    assert ws.cell(row=s + 3, column=4).value == 10 * count

    # merged ranges: the 20 header ranges stay, the 7 summary-block ranges move with the rows, none lies inside the trip table
    merged = {str(x) for x in ws.merged_cells.ranges}
    assert merged == _shifted(extra), sorted(merged ^ _shifted(extra))
    for rng in ws.merged_cells.ranges:
        assert not (rng.min_row <= 6 + count and rng.max_row >= 7), f"merged range {rng} overlaps the trip table"
    # no stray values hidden under merged non-anchor cells
    for rng in ws.merged_cells.ranges:
        for row in ws.iter_rows(min_row=rng.min_row, max_row=rng.max_row, min_col=rng.min_col, max_col=rng.max_col):
            for cell in row:
                if (cell.row, cell.column) != (rng.min_row, rng.min_col):
                    assert getattr(cell, "value", None) is None


def test_template_merged_sanity():
    merged = _template_merged()
    assert {"B42:C42", "D42:I42", "B43:C43", "D43:I43", "B44:C44", "D44:I44", "J44:K44"} <= merged


def test_35_rows_summary_ranges_moved_by_exactly_one_row_literal(client, seed, db):
    """Expectation written out by hand, independent of openpyxl's CellRange.shift used by the code under test."""
    _make_trips(db, seed, 35, False)
    ws = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))["03_2026"]
    merged = {str(x) for x in ws.merged_cells.ranges}
    assert {"B43:C43", "D43:I43", "B44:C44", "D44:I44", "B45:C45", "D45:I45", "J45:K45"} <= merged
    assert not ({"B42:C42", "D42:I42", "J44:K44"} & merged)
    header = {"A1:K1", "A2:C2", "D2:G2", "H2:I2", "J2:K2", "A3:B3", "E3:G3", "H3:I3", "J3:K3", "A4:B4", "E4:G4", "H4:I4", "J4:K4", "A5:A6", "B5:B6", "C5:D5", "E5:F5", "G5:I5", "J5:J6", "K5:K6"}
    assert merged == header | {"B43:C43", "D43:I43", "B44:C44", "D44:I44", "B45:C45", "D45:I45", "J45:K45"}


def _height(ws, row):
    dim = ws.row_dimensions.get(row)
    return dim.height if dim is not None else None


@pytest.mark.parametrize("count", [34, 35, 36, 45, 68])
def test_item13_row_heights_move_with_the_summary_block(client, seed, db, count):
    """openpyxl's insert_rows moves cells but not row heights: the 16 pt rows of the summary block must follow the
    block, the inserted rows get the height of the last trip row, and no stale height stays behind."""
    _make_trips(db, seed, count, False)
    ws = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))["03_2026"]
    template = load_workbook(TRIPS_TEMPLATE_XLSX)["03_2026"]
    extra = max(0, count - BASE_CAPACITY)
    last = template.max_row + extra + 2
    for row in range(1, last + 1):
        if row < SUMMARY_ROW:
            expected = _height(template, row)
        elif row < SUMMARY_ROW + extra:
            expected = _height(template, SUMMARY_ROW - 1)  # inserted rows copy the last trip row
        else:
            expected = _height(template, row - extra)
        assert _height(ws, row) == expected, f"row {row}: {_height(ws, row)} != {expected} (count {count})"


@pytest.mark.parametrize("count", [0, 34, 35, 45, 90])
def test_print_setup_covers_the_whole_table_one_page_wide(client, seed, db, count):
    """0.7.0 B4: the template has no print setup, so an exported month printed 3 pages wide and cut the table at the
    right edge. The filled sheet gets a print area down to the last summary row (moved with the inserted rows), fit to
    one page wide, any number of pages high, landscape."""
    _make_trips(db, seed, count, False)
    ws = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx"))["03_2026"]
    extra = max(0, count - BASE_CAPACITY)
    assert ws.print_area == f"'03_2026'!$A$1:$K${SUMMARY_ROW + 3 + extra}", ws.print_area
    assert ws.sheet_properties.pageSetUpPr.fitToPage is True
    assert (ws.page_setup.fitToWidth, ws.page_setup.fitToHeight) == (1, 0)
    assert ws.page_setup.orientation == "landscape"


def test_print_setup_is_set_on_every_filled_sheet_of_the_full_export(client, seed, db):
    _make_trips(db, seed, 36, False)
    wb = load_xlsx(client.get(f"/month-plans/{seed['plan_id']}/full-export.xlsx"))
    ws = wb["03_2026"]
    assert ws.print_area == f"'03_2026'!$A$1:$K${SUMMARY_ROW + 3 + 2}", ws.print_area
    assert ws.page_setup.fitToWidth == 1 and ws.page_setup.fitToHeight == 0


def test_template_texts_have_the_corrected_diacritics():
    """0.7.0 B5: 'Počiatočny' -> 'Počiatočný', 'STAV TACHOMETRU' -> 'STAV TACHOMETRA' in every month sheet of the template."""
    wb = load_workbook(TRIPS_TEMPLATE_XLSX)
    for ws in wb.worksheets:
        texts = {c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)}
        assert "Počiatočný stav km:" in texts and "STAV TACHOMETRA" in texts, ws.title
        assert "Počiatočny stav km:" not in texts and "STAV TACHOMETRU" not in texts, ws.title


def _two_plans_2027(client, seed):
    for month in (1, 2):
        r = client.post("/month-plans", json={"vehicle_id": seed["vehicle_id"], "driver_id": seed["driver_id"], "year": 2027, "month": month,
                                              "base_address": "Test Base Street 1, Testville", "start_odometer_km": 1000 * month, "end_odometer_km": 1000 * month + 50})
        assert r.status_code == 200, r.text
        if month == 1:
            first = r.json()["id"]
    return first


@pytest.mark.parametrize("endpoint", ["full-export.xlsx", "trips.xlsx"])
def test_every_month_sheet_of_a_2027_export_carries_the_exported_year_and_company(client, seed, db, endpoint):
    """0.7.0 B8: a month without a plan used to keep the template header (company 'airo, s.r.o.', year 2026) under a sheet
    retitled to 2027. Now it carries the exported year and the settings company, like a filled month."""
    first = _two_plans_2027(client, seed)
    wb = load_xlsx(client.get(f"/month-plans/{first}/{endpoint}"))
    month_sheets = [ws for ws in wb.worksheets if ws.title[:2].isdigit()]
    assert [ws.title for ws in month_sheets] == [f"{m:02d}_2027" for m in range(1, 13)]
    for ws in month_sheets:
        assert ws["J4"].value == 2027, (ws.title, ws["J4"].value)
        assert ws["J2"].value == "Test Company", (ws.title, ws["J2"].value)
    # the month cell and the filled months' other header cells are untouched
    assert [ws["J3"].value for ws in month_sheets][:3] == ["Január", "Február", "Marec"]
    assert month_sheets[0]["A3"].value == "ŠPZ : TEST-001" and month_sheets[5]["A3"].value == "ŠPZ :"
