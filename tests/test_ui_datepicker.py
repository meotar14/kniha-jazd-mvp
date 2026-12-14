"""Every calendar-date input of app/static/index.html is a native <input type="date"> (value always ISO).
Structural check on the markup text + node tests of the helper and of the edit-save round trip. NO browser run here."""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, needs_node, run_node

# Every place where the user enters a calendar date (see the inventory in the release report). A new date field
# forgotten as a plain text input must be added here and fails loudly otherwise.
DATE_FIELD_IDS = ["t_date", "t_date_to", "r_date", "holiday_date", "edit_trip_date", "edit_trip_date_to", "edit_refuel_date"]


def _input_tag(html: str, field_id: str) -> str:
    matches = re.findall(rf"<input\b[^>]*\bid=\"{field_id}\"[^>]*>", html)
    assert len(matches) == 1, f"expected exactly one <input id=\"{field_id}\">, found {len(matches)}"
    return matches[0]


@pytest.mark.parametrize("field_id", DATE_FIELD_IDS)
def test_date_field_is_native_date_input(field_id):
    tag = _input_tag(INDEX_HTML.read_text(encoding="utf-8"), field_id)
    assert 'type="date"' in tag, tag
    assert "dd.mm.rrrr" not in tag, "Slovak-format placeholder must be gone"


def _all_input_tags(html: str) -> list[str]:
    return re.findall(r"<input\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", html)


def _attr(tag: str, name: str):
    m = re.search(rf"\b{name}\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag)
    return (m.group(1) if m.group(1) is not None else m.group(2)) if m else None


def test_no_other_text_input_looks_like_a_date_field():
    html = INDEX_HTML.read_text(encoding="utf-8")
    tags = _all_input_tags(html)
    assert len(tags) > 30, "input scan found suspiciously few inputs"
    for tag in tags:
        field_id = _attr(tag, "id")
        if field_id and "date" in field_id:
            assert field_id in DATE_FIELD_IDS, f"date-like input {field_id} is not in DATE_FIELD_IDS"
            assert _attr(tag, "type") == "date", tag
        placeholder = _attr(tag, "placeholder") or ""
        assert not re.search(r"dd\.mm|rrrr", placeholder, re.I), f"date-format placeholder left: {tag}"


def test_single_quoted_input_is_scanned():
    assert _all_input_tags("<input id='x_date' type='date' />") == ["<input id='x_date' type='date' />"]
    assert _attr("<input id='x_date' placeholder='dd.mm.rrrr' />", "placeholder") == "dd.mm.rrrr"


def test_removed_date_conversion_leaves_no_trace():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "normalizeDateForApi" not in html
    assert "dd.mm.rrrr" not in html


def test_dark_theme_sets_color_scheme_dark_and_light_default():
    html = INDEX_HTML.read_text(encoding="utf-8")
    dark = re.search(r'body\[data-theme="dark"\]\s*\{([^}]*)\}', html).group(1)
    assert re.search(r"color-scheme:\s*dark", dark)
    root = re.search(r":root\s*\{([^}]*)\}", html).group(1)
    assert re.search(r"color-scheme:\s*light", root)


ISO_CASES = [
    ("2026-12-13", "2026-12-13"),
    ("2026-12-13T08:30:00", "2026-12-13"),
    ("2026-12-13T08:30:00Z", "2026-12-13"),
    ("", ""),
    (None, ""),
    ("garbage", ""),
    ("13.12.2026", ""),
    (20261213, ""),
]


@needs_node
@pytest.mark.parametrize("value,expected", ISO_CASES)
def test_iso_date_part(value, expected):
    out = run_node("", ["isoDatePart"], f"console.log(JSON.stringify({{r: isoDatePart({json.dumps(value)})}}));")
    assert out["r"] == expected


EDIT_STUBS = """
let captured = {};
function openFormModal(title, html, onSubmit) { captured = { html, onSubmit }; }
function closeFormModal() {}
function show(m) { messages.push(m); }
function showError(e) { show(typeof e === "string" ? e : e.message); }
async function loadTripsFiltered() {}
async function loadRefuelsByMonth() {}
function customersForVehicle() { return []; }
const plansCache = [{ id: 1, vehicle_id: 1, month_name: "Január", year: 2026, vehicle_plate_number: "XX000XX", driver_name: "Test" }];
const allPlansCache = plansCache;
const tripsCache = [ROW_TRIP];
const refuelsCache = [ROW_REFUEL];
let sent = null;
async function callApi(url, method, body) { sent = { url, method, body }; return {}; }
// minimal DOM: values are read back out of the generated markup, so what the user would see is what is saved
const overrides = {};
const messages = [];
const document = { getElementById(id) {
  if (id in overrides) return { value: overrides[id], checked: false };
  const m = captured.html.match(new RegExp("<(input|select)[^>]*\\\\bid=\\"" + id + "\\"[^>]*>"));
  if (!m) return { value: "", checked: false };
  const v = m[0].match(/\\bvalue="([^"]*)"/);
  return { value: v ? v[1] : "", checked: /\\bchecked\\b/.test(m[0]) };
} };
"""
FUNCS = ["escapeAttr", "isoDatePart", "formatDateSk", "editTrip", "editRefuel"]


def _roundtrip(kind, row):
    stubs = (
        EDIT_STUBS.replace("ROW_TRIP", json.dumps(row if kind == "trip" else {"id": 0}))
        .replace("ROW_REFUEL", json.dumps(row if kind == "refuel" else {"id": 0}))
    )
    call = "editTrip(7)" if kind == "trip" else "editRefuel(7)"
    return run_node(
        stubs,
        FUNCS,
        f"""
        await {call};
        const shownDates = Array.from(captured.html.matchAll(/type="date"[^>]*value="([^"]*)"|value="([^"]*)"[^>]*type="date"/g)).map(m => m[1] ?? m[2]);
        await captured.onSubmit();
        console.log(JSON.stringify({{ shownDates, body: sent.body }}));
        """,
    )


@needs_node
@pytest.mark.parametrize("trip_date,end_date", [("2026-03-02", "2026-03-04"), ("2027-12-31", None), ("2026-01-09", "")])
def test_edit_trip_save_without_change_returns_same_iso(trip_date, end_date):
    row = {"id": 7, "month_plan_id": 1, "customer_id": None, "trip_date": trip_date, "trip_end_date": end_date,
           "start_address": "A", "end_address": "B", "distance_km": 10, "note": None}
    out = _roundtrip("trip", row)
    assert out["body"]["trip_date"] == trip_date
    assert out["body"]["trip_end_date"] == (end_date or None)
    assert out["shownDates"][0] == trip_date


@needs_node
def test_edit_trip_timestamp_value_goes_out_as_date_only():
    row = {"id": 7, "month_plan_id": 1, "trip_date": "2026-03-02T00:00:00", "trip_end_date": None,
           "start_address": "A", "end_address": "B", "distance_km": 1, "note": None}
    assert _roundtrip("trip", row)["body"]["trip_date"] == "2026-03-02"


@needs_node
@pytest.mark.parametrize("refuel_date", ["2026-03-02", "2027-12-31"])
def test_edit_refuel_save_without_change_returns_same_iso(refuel_date):
    row = {"id": 7, "month_plan_id": 1, "refuel_date": refuel_date, "liters": 40, "total_price_eur": None,
           "location_city": None, "is_foreign": False, "odometer_km": None}
    assert _roundtrip("refuel", row)["body"]["refuel_date"] == refuel_date


def _cleared(kind, row, field):
    stubs = (
        EDIT_STUBS.replace("ROW_TRIP", json.dumps(row if kind == "trip" else {"id": 0}))
        .replace("ROW_REFUEL", json.dumps(row if kind == "refuel" else {"id": 0}))
    )
    call = "editTrip(7)" if kind == "trip" else "editRefuel(7)"
    return run_node(
        stubs, FUNCS,
        f"""
        await {call};
        overrides[{json.dumps(field)}] = "";
        await captured.onSubmit();
        console.log(JSON.stringify({{ sent, messages }}));
        """,
    )


@needs_node
def test_edit_trip_cleared_required_date_sends_nothing():
    row = {"id": 7, "month_plan_id": 1, "trip_date": "2026-03-02", "trip_end_date": "2026-03-04",
           "start_address": "A", "end_address": "B", "distance_km": 1, "note": None}
    out = _cleared("trip", row, "edit_trip_date")
    assert out["sent"] is None and out["messages"] == ["Vyber dátum."]


@needs_node
def test_edit_trip_cleared_end_date_stays_optional():
    row = {"id": 7, "month_plan_id": 1, "trip_date": "2026-03-02", "trip_end_date": "2026-03-04",
           "start_address": "A", "end_address": "B", "distance_km": 1, "note": None}
    out = _cleared("trip", row, "edit_trip_date_to")
    assert out["sent"]["body"]["trip_end_date"] is None and out["sent"]["body"]["trip_date"] == "2026-03-02"


@needs_node
def test_edit_refuel_cleared_required_date_sends_nothing():
    row = {"id": 7, "month_plan_id": 1, "refuel_date": "2026-03-02", "liters": 40, "total_price_eur": None,
           "location_city": None, "is_foreign": False, "odometer_km": None}
    out = _cleared("refuel", row, "edit_refuel_date")
    assert out["sent"] is None and out["messages"] == ["Vyber dátum tankovania."]
