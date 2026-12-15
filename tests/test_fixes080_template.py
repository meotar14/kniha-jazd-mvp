"""0.8.0 X3: texts and formulas of the xlsx template. No number changes its meaning; only wording, spaces, one wrong reference."""
import io
import re

from openpyxl import load_workbook

from app.exports import TRIPS_TEMPLATE_XLSX


def _template():
    return load_workbook(TRIPS_TEMPLATE_XLSX)


def test_no_space_before_a_colon_and_no_trailing_spaces_in_template_labels():
    for ws in _template().worksheets:
        for row in ws.iter_rows(min_row=1, max_row=47):
            for c in row:
                if isinstance(c.value, str) and not c.value.startswith("="):
                    assert " :" not in c.value, (ws.title, c.coordinate, c.value)
                    assert c.value == c.value.strip(), (ws.title, c.coordinate, repr(c.value))


def test_g40_follows_the_pattern_of_its_neighbours():
    for ws in _template().worksheets:
        # every start-of-trip cell takes the previous row's end: G(n) = H(n-1)
        for r in range(8, 41):
            assert ws[f"G{r}"].value == f"=H{r - 1}", (ws.title, r, ws[f"G{r}"].value)


def test_average_consumption_cell_shows_its_unit():
    ws = _template()["01_2026"]
    assert "l/100 km" in ws["E4"].number_format


def test_filled_sheet_prints_spz_without_space_before_colon(client, seed):
    r = client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx")
    ws = load_workbook(io.BytesIO(r.content))["03_2026"]
    assert ws["A3"].value == "ŠPZ: TEST-001"
    assert ws["E4"].value == 6  # the number itself is unchanged, only its format carries the unit


def test_empty_company_name_leaves_the_field_empty_on_filled_and_unfilled_sheets(client, seed, db):
    from app import models

    db.query(models.AppSettings).one().company_name = ""
    db.commit()
    r = client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx")
    wb = load_workbook(io.BytesIO(r.content))
    for title in ("03_2026", "04_2026"):
        assert wb[title]["J2"].value in (None, ""), (title, wb[title]["J2"].value)
        assert wb[title]["H2"].value == "Spoločnosť:"


def test_template_summary_block_ends_in_the_row_the_print_area_assumes():
    from app.exports import SUMMARY_BASE_ROW, TEMPLATE_LAST_ROW, TRIP_ROWS_BASE_CAPACITY

    assert 7 + TRIP_ROWS_BASE_CAPACITY == SUMMARY_BASE_ROW
    for ws in _template().worksheets:
        assert ws.cell(row=SUMMARY_BASE_ROW, column=2).value == "Súhrn:"
        assert ws.cell(row=TEMPLATE_LAST_ROW, column=2).value == "Prejdené km:"
        for row in ws.iter_rows(min_row=TEMPLATE_LAST_ROW + 1, max_row=ws.max_row):
            assert all(c.value is None for c in row), (ws.title, row[0].coordinate)
