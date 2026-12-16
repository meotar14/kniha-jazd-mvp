"""0.9.0 R7: a refuel city that starts with '=' must stay TEXT in the Tankovania sheet (openpyxl would write a formula)."""
import io
import re
import zipfile
from datetime import date

import pytest
from openpyxl import load_workbook

from app import models

CITIES = ["=1+1", "=HYPERLINK(\"http://example.invalid\",\"x\")", "=cmd|'/c calc'!A1", "Bratislava", "+1+1", "@SUM(1)", "= leading space"]


@pytest.fixture
def export(client, db, seed):
    plan = models.MonthPlan(vehicle_id=seed["vehicle_id"], driver_id=seed["driver_id"], year=2027, month=3,
                            base_address="Test Base Street 1, Testville", start_odometer_km=20000, end_odometer_km=20100)
    db.add(plan)
    db.commit()
    for i, city in enumerate(CITIES):
        db.add(models.Refuel(month_plan_id=plan.id, refuel_date=date(2027, 3, i + 1), liters=10.0 + i, total_price_eur=20.0 + i,
                             location_city=city, is_foreign=False))
    db.commit()
    r = client.get(f"/month-plans/{plan.id}/full-export.xlsx")
    assert r.status_code == 200
    return r.content


def test_city_cells_are_string_cells_with_the_exact_original_text(export):
    ws = load_workbook(io.BytesIO(export))["Tankovania"]
    for row, city in enumerate(CITIES, start=2):
        cell = ws.cell(row=row, column=5)
        assert cell.data_type == "s" and cell.value == city, (row, cell.data_type, cell.value)


def _refuel_sheet_xml(content: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        workbook = z.read("xl/workbook.xml").decode("utf-8")
        rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
        rid = re.search(r'<sheet [^>]*name="Tankovania"[^>]*r:id="([^"]+)"', workbook).group(1)
        target = re.search(rf'<Relationship [^>]*Id="{rid}"[^>]*Target="([^"]+)"|<Relationship [^>]*Target="([^"]+)"[^>]*Id="{rid}"', rels)
        path = (target.group(1) or target.group(2)).lstrip("/")
        return z.read(path if path.startswith("xl/") else "xl/" + path).decode("utf-8")


def test_no_formula_element_in_the_saved_refuel_sheet(export):
    xml = _refuel_sheet_xml(export)
    assert "<sheetData>" in xml and not re.search(r"<f[ >/]", xml)
    assert re.search(r'<c [^>]*t="(s|inlineStr)"', xml)       # the city cells are string cells


def test_numbers_and_dates_of_the_sheet_are_unchanged(export):
    ws = load_workbook(io.BytesIO(export))["Tankovania"]
    assert ws.cell(row=2, column=3).value == 10.0 and ws.cell(row=2, column=4).value == 20.0
    assert ws.cell(row=2, column=3).data_type == "n"
    assert ws.cell(row=2, column=6).value == "nie" and ws.cell(row=2, column=1).value == "Marec"
