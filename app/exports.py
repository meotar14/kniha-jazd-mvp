import csv
import re
from copy import copy
from io import BytesIO, StringIO
from pathlib import Path

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.properties import PageSetupProperties

from . import models


TRIPS_TEMPLATE_XLSX = Path(__file__).parent / "templates" / "kniha_jazd_template.xlsx"


MONTH_NAMES_SK = {
    1: "január",
    2: "február",
    3: "marec",
    4: "apríl",
    5: "máj",
    6: "jún",
    7: "júl",
    8: "august",
    9: "september",
    10: "október",
    11: "november",
    12: "december",
}


# Notes of generated trips: the old rows in the database keep the form without diacritics, new rows use the correct one.
AUTO_GENERATED_MARKERS = ("auto-generated", "automaticky generovana jazda", "automaticky generovaná jazda")


def trip_purpose_label(trip: models.Trip) -> str:
    if trip.is_private:
        return "Súkromná jazda"
    if trip.note:
        note = trip.note.strip()
        normalized_note = note.lower()
        if not trip.generated and note:
            return note
        if not any(marker in normalized_note for marker in AUTO_GENERATED_MARKERS):
            return note
    if trip.customer:
        return f"Cesta k zákazníkovi: {trip.customer.name}"
    return "Služobná cesta"


def format_date_sk(date_iso: str) -> str:
    parts = date_iso.split("-")
    if len(parts) != 3:
        return date_iso
    return f"{parts[2]}.{parts[1]}.{parts[0]}"


def build_trip_odometer_rows(month_plan: models.MonthPlan, trips: list[models.Trip]) -> list[dict]:
    rows: list[dict] = []
    odometer = float(month_plan.start_odometer_km)
    for trip in sorted(trips, key=lambda t: (t.trip_date, t.id)):
        start_km = round(odometer, 1)
        end_km = round(start_km + trip.distance_km, 1)
        odometer = end_km
        rows.append(
            {
                "trip": trip,
                "odometer_start_km": start_km,
                "odometer_end_km": end_km,
            }
        )
    return rows


def render_trip_export_csv(rows: list[dict]) -> str:
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Meno vodiča",
            "ŠPZ",
            "Dátum cesty",
            "Km na začiatku",
            "Km na konci",
            "Účel cesty",
            "Štartová adresa",
            "Cieľová adresa",
            "Vzdialenosť (km)",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row["driver_name"],
                row["plate_number"],
                row["trip_date"],
                row["odometer_start_km"],
                row["odometer_end_km"],
                row["purpose"],
                row["start_address"],
                row["end_address"],
                row["distance_km"],
            ]
        )
    return buffer.getvalue()


EXPORT_AUTHOR = "Kniha jázd"


def neutralize_workbook_properties(workbook) -> None:
    """File properties of an export: the application as author and last editor, nothing personal. The template carries
    the names of the people who made it; they must not travel in every file a user sends to an office."""
    props = workbook.properties
    props.creator = EXPORT_AUTHOR
    props.lastModifiedBy = EXPORT_AUTHOR
    for name in ("title", "subject", "keywords", "description", "category"):
        setattr(props, name, None)


def render_trip_export_xlsx(rows: list[dict]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Kniha jázd"
    headers = [
        "Meno vodiča",
        "ŠPZ",
        "Dátum cesty",
        "Km na začiatku",
        "Km na konci",
        "Účel cesty",
        "Štartová adresa",
        "Cieľová adresa",
        "Vzdialenosť (km)",
    ]
    sheet.append(headers)
    for row in rows:
        sheet.append(
            [
                row["driver_name"],
                row["plate_number"],
                row["trip_date"],
                row["odometer_start_km"],
                row["odometer_end_km"],
                row["purpose"],
                row["start_address"],
                row["end_address"],
                row["distance_km"],
            ]
        )
    neutralize_workbook_properties(workbook)
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _retitle_month_sheets(workbook, year: int) -> None:
    """Rename every month tab (MM_YYYY) of an exported workbook to MM_<year>, keeping the template order. A tab whose
    new name is already taken is left as it is: a sheet is never overwritten or dropped. The template has no defined
    names, print areas, hyperlinks or formulas that refer to a sheet by title, so nothing else needs updating."""
    for sheet in list(workbook.worksheets):
        match = re.fullmatch(r"(\d{2})_(\d{4})", sheet.title)
        if not match or int(match.group(2)) == year:
            continue
        new_title = f"{match.group(1)}_{year}"
        if new_title not in workbook.sheetnames:
            sheet.title = new_title


def _load_template_workbook(year: int):
    workbook = load_workbook(TRIPS_TEMPLATE_XLSX)
    _retitle_month_sheets(workbook, year)
    return workbook


PAPER_SIZE_A4 = 9
PRINT_TITLE_ROWS = "5:6"
TRIP_ROWS_BASE_CAPACITY = 34  # trip rows 7..40 of the template
SUMMARY_BASE_ROW = 41  # "Súhrn:"; three more rows follow (odometer start, end, driven km)
TEMPLATE_LAST_ROW = SUMMARY_BASE_ROW + 3


def apply_month_print_setup(sheet, last_row: int = TEMPLATE_LAST_ROW) -> None:
    """Print setup of one month sheet, filled or not (the template carries none, so a printed month ran 3 pages wide in
    portrait): print area down to `last_row`, A4 landscape, one page wide and as many pages high as needed, with the
    column header rows (5-6) repeated on every following page of a long month."""
    sheet.print_area = f"A1:K{last_row}"
    sheet.print_title_rows = PRINT_TITLE_ROWS
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = PAPER_SIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0


REFUEL_SHEET_COLUMN_WIDTHS = {"A": 12, "B": 13, "C": 9, "D": 11, "E": 24, "F": 13, "G": 17}


def format_refuels_sheet(sheet) -> None:
    """Column widths for the 'Tankovania' sheet (a date such as 08.01.2027 was clipped) and A4 landscape, one page wide.
    Also keeps every text cell that starts with '=' a TEXT cell (the refuel city is free text and openpyxl would turn a
    leading '=' into a formula): the sheet only holds values, never formulas."""
    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"
    for letter, width in REFUEL_SHEET_COLUMN_WIDTHS.items():
        sheet.column_dimensions[letter].width = width
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = PAPER_SIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "1:1"


def stamp_unfilled_month_headers(workbook, filled_sheets, year: int, company_name: str | None) -> None:
    """A month without a plan is not filled, so it kept the template header (company, year 2026) under a tab retitled for
    the exported year. Write the exported year (J4) and the company (J2) into it, as _fill_template_month_sheet does for
    a filled month, and give it the same print setup; nothing else on the sheet changes."""
    filled = {id(sheet) for sheet in filled_sheets}
    for sheet in workbook.worksheets:
        if id(sheet) not in filled and re.fullmatch(r"\d{2}_\d{4}", sheet.title):
            sheet["J2"] = company_name or ""
            sheet["J4"] = year
            apply_month_print_setup(sheet)


def _resolve_template_sheet(workbook, month: int, year: int):
    preferred_sheet = f"{month:02d}_{year}"
    fallback_sheet = f"{month:02d}_2026"
    if preferred_sheet in workbook.sheetnames:
        return workbook[preferred_sheet]
    elif fallback_sheet in workbook.sheetnames:
        return workbook[fallback_sheet]
    raise HTTPException(status_code=400, detail=f"V šablóne sa nenašiel hárok pre mesiac {month}")


def _fill_template_month_sheet(
    sheet,
    month_plan: models.MonthPlan,
    trips: list[models.Trip],
    company_name: str | None,
) -> None:

    data_start_row = 7
    base_capacity = TRIP_ROWS_BASE_CAPACITY
    summary_base_row = SUMMARY_BASE_ROW
    used_rows = len(trips)
    extra_rows = max(0, used_rows - base_capacity)

    month_name_display = MONTH_NAMES_SK.get(month_plan.month, str(month_plan.month)).capitalize()
    sheet["D2"] = month_plan.driver.full_name
    sheet["J2"] = company_name or ""
    sheet["A3"] = f"ŠPZ: {month_plan.vehicle.plate_number}"
    sheet["A4"] = f"Značka vozidla: {month_plan.vehicle.model}"
    sheet["E4"] = month_plan.vehicle.expected_consumption_l_per_100km
    sheet["J3"] = month_name_display
    sheet["J4"] = month_plan.year

    # For bigger exports, push summary rows down and clone row styles so layout stays usable.
    if extra_rows > 0:
        sheet.insert_rows(summary_base_row, amount=extra_rows)
        # insert_rows moves the cells but not the merged ranges: shift the ranges of the summary block with the rows,
        # otherwise they stay at the old rows and swallow trip cells (odometer start/end, km) of the table.
        summary_merges = [rng for rng in sheet.merged_cells.ranges if rng.min_row >= summary_base_row]
        for rng in summary_merges:
            sheet.merged_cells.remove(rng)
        for rng in summary_merges:
            rng.shift(row_shift=extra_rows)
            sheet.merged_cells.add(rng)
        # Row heights are not moved by insert_rows either: shift the heights of the summary block with it.
        moved_heights = {r: dim.height for r, dim in list(sheet.row_dimensions.items()) if r >= summary_base_row}
        for r in moved_heights:
            sheet.row_dimensions[r].height = None
        for r, height in moved_heights.items():
            sheet.row_dimensions[r + extra_rows].height = height
        for i in range(extra_rows):
            src_row = data_start_row + base_capacity - 1
            dst_row = src_row + 1 + i
            for col in range(1, 12):  # A..K
                src_cell = sheet.cell(row=src_row, column=col)
                dst_cell = sheet.cell(row=dst_row, column=col)
                dst_cell._style = copy(src_cell._style)
                if src_cell.has_style and src_cell.number_format:
                    dst_cell.number_format = src_cell.number_format
            if src_row in sheet.row_dimensions:
                sheet.row_dimensions[dst_row].height = sheet.row_dimensions[src_row].height

    max_trip_rows = max(base_capacity, used_rows)
    # Clean trip table cells to avoid stale values from template.
    for row_no in range(data_start_row, data_start_row + max_trip_rows):
        for col in range(1, 12):  # A..K
            sheet.cell(row=row_no, column=col).value = None

    odometer_rows = build_trip_odometer_rows(month_plan, trips)
    for index, trip_row in enumerate(odometer_rows, start=1):
        trip = trip_row["trip"]
        row_no = data_start_row + index - 1
        start_km = trip_row["odometer_start_km"]
        end_km = trip_row["odometer_end_km"]

        sheet[f"A{row_no}"] = index
        sheet[f"B{row_no}"] = format_date_sk(trip.trip_date.isoformat())
        sheet[f"C{row_no}"] = "" if trip.is_private else trip.start_address
        sheet[f"D{row_no}"] = "" if trip.is_private else trip.end_address
        sheet[f"E{row_no}"] = ""
        sheet[f"F{row_no}"] = ""
        sheet[f"G{row_no}"] = start_km
        sheet[f"H{row_no}"] = end_km
        sheet[f"I{row_no}"] = round(trip.distance_km, 1)
        sheet[f"J{row_no}"] = month_plan.driver.full_name
        sheet[f"K{row_no}"] = trip_purpose_label(trip)

    summary_row = summary_base_row + extra_rows
    service_km = round(sum(t.distance_km for t in trips), 1)
    final_odometer = float(month_plan.end_odometer_km)
    sheet[f"I{summary_row}"] = service_km
    sheet[f"D{summary_row + 1}"] = month_plan.start_odometer_km
    sheet[f"D{summary_row + 2}"] = final_odometer
    sheet[f"D{summary_row + 3}"] = round(final_odometer - month_plan.start_odometer_km, 1)

    # The template carries no print setup: set it on the output, down to the last summary row (it moved with the inserted rows).
    apply_month_print_setup(sheet, summary_row + 3)

    # A year other than the template's (2026) resolves to the 2026 sheet of that month: title it for the exported year.
    # The template has no defined names, print areas, hyperlinks or cross-sheet formulas that refer to a sheet title.
    target_title = f"{month_plan.month:02d}_{month_plan.year}"
    if sheet.title != target_title and target_title not in sheet.parent.sheetnames:
        sheet.title = target_title


def build_export_rows_for_month_plan(month_plan: models.MonthPlan, trips: list[models.Trip]) -> list[dict]:
    rows: list[dict] = []
    for trip_row in build_trip_odometer_rows(month_plan, trips):
        trip = trip_row["trip"]
        rows.append(
            {
                "driver_name": month_plan.driver.full_name,
                "plate_number": month_plan.vehicle.plate_number,
                "trip_date": format_date_sk(trip.trip_date.isoformat()),
                "odometer_start_km": trip_row["odometer_start_km"],
                "odometer_end_km": trip_row["odometer_end_km"],
                "purpose": trip_purpose_label(trip),
                "start_address": "" if trip.is_private else trip.start_address,
                "end_address": "" if trip.is_private else trip.end_address,
                "distance_km": trip.distance_km,
            }
        )
    return rows


def build_export_rows_for_mixed_trips(trips: list[models.Trip]) -> list[dict]:
    rows: list[dict] = []
    trips_by_plan: dict[int, list[models.Trip]] = {}
    for trip in trips:
        trips_by_plan.setdefault(trip.month_plan_id, []).append(trip)
    for plan_id, grouped_trips in trips_by_plan.items():
        month_plan = grouped_trips[0].month_plan
        for trip_row in build_trip_odometer_rows(month_plan, grouped_trips):
            trip = trip_row["trip"]
            rows.append(
                {
                    "driver_name": month_plan.driver.full_name,
                    "plate_number": month_plan.vehicle.plate_number,
                    "trip_date": format_date_sk(trip.trip_date.isoformat()),
                    "odometer_start_km": trip_row["odometer_start_km"],
                    "odometer_end_km": trip_row["odometer_end_km"],
                    "purpose": trip_purpose_label(trip),
                    "start_address": "" if trip.is_private else trip.start_address,
                    "end_address": "" if trip.is_private else trip.end_address,
                    "distance_km": trip.distance_km,
                }
            )
    return rows
