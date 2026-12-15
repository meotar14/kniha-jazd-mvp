"""0.8.0 X1/X2: print setup of EVERY month sheet (filled or not) and of the refuel sheet; text clipping in the trip sheet."""
import io
import re
import shutil
import subprocess
from datetime import date

import pytest
from openpyxl import load_workbook

from app import models



def _plan_2027(db, seed, month=3):
    plan = models.MonthPlan(
        vehicle_id=seed["vehicle_id"], driver_id=seed["driver_id"], year=2027, month=month,
        base_address="Test Base Street 1, Testville", start_odometer_km=20000, end_odometer_km=20100,
    )
    db.add(plan)
    db.commit()
    return plan.id


def _export_2027(client, db, seed, trips=3):
    plan_id = _plan_2027(db, seed)
    for i in range(trips):
        r = client.post("/trips", json={
            "month_plan_id": plan_id, "trip_date": date(2027, 3, (i % 28) + 1).isoformat(),
            "start_address": "Test Base Street 1, Testville", "end_address": f"Test Destination {i}, Testville",
            "distance_km": 5.0, "note": f"Trip {i}",
        })
        assert r.status_code == 200, r.text
    r = client.get(f"/month-plans/{plan_id}/full-export.xlsx")
    assert r.status_code == 200
    return load_workbook(io.BytesIO(r.content)), r.content


def _month_sheets(wb):
    return [ws for ws in wb.worksheets if re.fullmatch(r"\d{2}_\d{4}", ws.title)]


def test_every_month_sheet_filled_or_not_has_the_same_print_setup(client, db, seed):
    wb, _ = _export_2027(client, db, seed)
    sheets = _month_sheets(wb)
    assert len(sheets) == 12
    for ws in sheets:
        assert ws.print_area == f"'{ws.title}'!$A$1:$K$44", (ws.title, ws.print_area)
        assert ws.page_setup.orientation == "landscape", ws.title
        assert ws.page_setup.paperSize == 9, ws.title
        assert ws.page_setup.fitToWidth == 1 and ws.page_setup.fitToHeight == 0, ws.title
        assert ws.sheet_properties.pageSetUpPr.fitToPage is True, ws.title
        assert ws.print_title_rows == "$5:$6", ws.title


def test_long_month_print_area_grows_and_keeps_title_rows(client, db, seed):
    wb, _ = _export_2027(client, db, seed, trips=40)
    ws = wb["03_2027"]
    assert ws.print_area == "'03_2027'!$A$1:$K$50"
    assert ws.print_title_rows == "$5:$6" and ws.page_setup.paperSize == 9


def test_refuel_sheet_has_column_widths_that_fit_a_date(client, db, seed):
    wb, _ = _export_2027(client, db, seed)
    ws = wb["Tankovania"]
    widths = {k: ws.column_dimensions[k].width for k in "ABCDEFG"}
    assert all(w and w >= 8 for w in widths.values()), widths
    assert widths["B"] >= 12  # 08.01.2027
    assert ws.page_setup.orientation == "landscape" and ws.page_setup.paperSize == 9


def test_trip_sheet_text_cells_wrap_or_shrink(client, db, seed):
    wb, _ = _export_2027(client, db, seed, trips=40)
    ws = wb["03_2027"]
    for coord in ["C7", "D7", "K7", "C40", "D40", "K40", "C46", "K46", "A4"]:
        al = ws[coord].alignment
        assert al.wrap_text or al.shrink_to_fit, coord
    # unfilled sheets get the same cell style from the template
    for coord in ["C7", "D7", "K7", "A4"]:
        al = wb["05_2027"][coord].alignment
        assert al.wrap_text or al.shrink_to_fit, coord


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice not available")
def test_real_proof_unfilled_months_print_on_one_page(client, db, seed, tmp_path):
    """OPTIONAL proof: converts the export with headless LibreOffice and counts PDF pages. The result depends on the
    LibreOffice version and font substitution, so it asserts an upper bound; skipped when soffice is missing. The soffice
    timeout (20 s) stays well below the 30 s test alarm of conftest."""
    wb, content = _export_2027(client, db, seed)
    xlsx = tmp_path / "e.xlsx"
    xlsx.write_bytes(content)
    out = tmp_path / "out"
    out.mkdir()
    profile = tmp_path / "profile"
    subprocess.run(
        ["soffice", f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "pdf", "--outdir", str(out), str(xlsx)],
        check=True, capture_output=True, timeout=20,
    )
    pdf = (out / "e.pdf").read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page(?![a-z])", pdf))
    # 12 month sheets (1 page each) + the refuel sheet (1 page): at least one page per sheet, never more than one each
    assert 12 <= pages <= 13, pages
