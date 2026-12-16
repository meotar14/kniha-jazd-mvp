"""0.9.0 date picker: the pure logic of the calendar (typed-entry parsing, month grid, min/max, Slovak labels, keyboard moves).
Functions are cut out of the page and run under node (no DOM); the DOM behaviour is in test_ui_datepicker_dom.py."""
import json

import pytest

from ui_helpers import needs_node, run_node

PARSE = ["u431Valid", "u431Iso", "u431ParseTyped"]


def call(names, expr, stubs=""):
    return run_node(stubs, names, f"console.log(JSON.stringify({{r: {expr}}}));")["r"]


# day first, never month first; a two-digit year is 20YY; unreadable or impossible dates are refused
TYPED = [
    ("3.12.2026", "2026-12-03"),
    ("03.12.2026", "2026-12-03"),
    ("03.12.26", "2026-12-03"),
    ("3/12/2026", "2026-12-03"),
    ("3. 12. 2026", "2026-12-03"),
    ("3. 12. 2026.", "2026-12-03"),
    ("  3-12-2026 ", "2026-12-03"),
    ("3122026", "2026-12-03"),
    ("03122026", "2026-12-03"),
    ("031226", "2026-12-03"),
    ("2026-12-03", "2026-12-03"),
    ("2026-1-3", "2026-01-03"),
    ("29.2.2024", "2024-02-29"),
    ("29.2.24", "2024-02-29"),
    ("12.3.2026", "2026-03-12"),      # day first: 12 March, not 3 December
    ("1.13.2026", None),               # no month 13: month-first is never tried
    ("31.2.2026", None),
    ("29.2.2026", None),
    ("31.4.2026", None),
    ("0.1.2026", None),
    ("3.0.2026", None),
    ("32.1.2026", None),
    ("2026-02-30", None),
    ("2026-13-01", None),
    ("3.12.202", None),
    ("3.12.20266", None),
    ("3.12", None),
    ("3.12.", None),
    ("abc", None),
    ("3.12.2026 x", None),
    ("<img src=x onerror=alert(1)>", None),
    ("12345", None),
    ("1234", None),
    ("", None),
    ("   ", None),
    ("3..12.2026", "2026-12-03"),     # a doubled separator is read as one
    # seven digits: read only when exactly ONE of d mm yyyy and dd m yyyy is a real date; both real (1.11 or 11.1) is not read (round 1, U5: a legal record never guesses)
    ("1112026", None),
    ("1122026", None),
    ("3122026", "2026-12-03"),
    ("3112026", None),
    ("3102026", "2026-10-03"),
    ("3012026", None),      # 3.01.2026 and 30.1.2026 are both real
]


@needs_node
@pytest.mark.parametrize("text,expected", TYPED)
def test_parse_typed(text, expected):
    assert call(PARSE, f"u431ParseTyped({json.dumps(text)})") == expected


@needs_node
def test_parse_seven_digits_fallback_and_refusal():
    # 3|12|2026 is a date (31|2|2026 is not); 3|00|2026 and 30|0|2026 are both nothing; 1|11|2026 and 11|1|2026 are both dates: not read (U5)
    assert call(PARSE, 'u431ParseTyped("1112026")') is None
    assert call(PARSE, 'u431ParseTyped("3122026")') == "2026-12-03"
    assert call(PARSE, 'u431ParseTyped("3002026")') is None
    assert call(PARSE, 'u431ParseTyped("2902024")') is None


GRID = ["u431Valid", "u431Iso", "u431Parts", "u431Weekday", "u431Grid"]


@needs_node
@pytest.mark.parametrize(
    "y,m,lead,days",
    [
        (2026, 12, 1, 31),   # 1 December 2026 is a Tuesday
        (2026, 2, 6, 28),    # 1 February 2026 is a Sunday
        (2024, 2, 3, 29),    # leap year, 1 February 2024 is a Thursday
        (2028, 2, 1, 29),    # leap year, Tuesday
        (2027, 2, 0, 28),    # 1 February 2027 is a Monday
        (2026, 6, 0, 30),    # 1 June 2026 is a Monday
        (2026, 3, 6, 31),
        (2025, 12, 0, 31),
    ],
)
def test_month_grid_is_monday_first(y, m, lead, days):
    g = call(GRID, f"u431Grid({y}, {m})")
    assert g["lead"] == lead and g["days"] == days
    cells = g["cells"]
    assert len(cells) == 42, "six rows always, so the popover keeps one height"
    assert cells[:lead] == [0] * lead
    assert cells[lead : lead + days] == list(range(1, days + 1))
    assert set(cells[lead + days :]) <= {0}


@needs_node
def test_weekday_is_monday_zero():
    for iso, wd in [("2026-12-07", 0), ("2026-12-03", 3), ("2026-12-13", 6), ("2024-02-29", 3)]:
        assert call(GRID, f"u431Weekday({json.dumps(iso)})") == wd


MOVE = ["u431Valid", "u431Iso", "u431Parts", "u431Weekday", "u431MonthShift", "u431Move"]
MOVES = [
    ("2026-12-03", "ArrowRight", False, "2026-12-04"),
    ("2026-12-03", "ArrowLeft", False, "2026-12-02"),
    ("2026-12-03", "ArrowDown", False, "2026-12-10"),
    ("2026-12-03", "ArrowUp", False, "2026-11-26"),
    ("2026-12-31", "ArrowRight", False, "2027-01-01"),
    ("2026-03-01", "ArrowLeft", False, "2026-02-28"),
    ("2026-12-03", "PageDown", False, "2027-01-03"),
    ("2026-12-03", "PageUp", False, "2026-11-03"),
    ("2026-01-31", "PageDown", False, "2026-02-28"),     # month end is clamped, not rolled into March
    ("2024-01-31", "PageDown", False, "2024-02-29"),
    ("2026-03-31", "PageUp", False, "2026-02-28"),
    ("2026-12-03", "PageDown", True, "2027-12-03"),
    ("2026-12-03", "PageUp", True, "2025-12-03"),
    ("2024-02-29", "PageDown", True, "2025-02-28"),      # year step from a leap day
    ("2024-02-29", "PageUp", True, "2023-02-28"),
    ("2026-12-03", "Home", False, "2026-11-30"),         # Thursday -> Monday of that week
    ("2026-12-03", "End", False, "2026-12-06"),          # -> Sunday
    ("2026-12-07", "Home", False, "2026-12-07"),
    ("2026-12-06", "Home", False, "2026-11-30"),
    ("2026-12-06", "End", False, "2026-12-06"),
    ("2026-12-03", "a", False, None),
    ("2026-12-03", "Enter", False, None),
    # page round 5 (PG9-7): the year limits 1000 and 9999 are walls, never a null date
    ("9999-12-31", "ArrowRight", False, None),
    ("9999-12-25", "ArrowDown", False, None),
    ("1000-01-01", "ArrowLeft", False, None),
    ("1000-01-03", "ArrowUp", False, None),
    ("9999-12-03", "PageDown", False, None),
    ("9999-06-03", "PageDown", True, None),
    ("1000-01-03", "PageUp", False, None),
    ("1000-06-03", "PageUp", True, None),
    ("9999-11-03", "PageDown", False, "9999-12-03"),
]


@needs_node
@pytest.mark.parametrize("iso,key,shift,expected", MOVES)
def test_keyboard_move(iso, key, shift, expected):
    assert call(MOVE, f"u431Move({json.dumps(iso)}, {json.dumps(key)}, {json.dumps(shift)})") == expected


RANGE = ["u431Valid", "u431Parts", "u431InRange", "u431Clamp"]


@needs_node
@pytest.mark.parametrize(
    "iso,mn,mx,inside,clamped",
    [
        ("2026-12-03", "", "", True, "2026-12-03"),
        ("2026-12-03", "2026-12-04", "", False, "2026-12-04"),
        ("2026-12-03", "2026-12-03", "2026-12-03", True, "2026-12-03"),
        ("2026-12-03", "", "2026-12-02", False, "2026-12-02"),
        ("2026-12-03", "2026-12-01", "2026-12-31", True, "2026-12-03"),
        ("2026-12-03", "garbage", "", True, "2026-12-03"),   # an unreadable bound is ignored
    ],
)
def test_min_max(iso, mn, mx, inside, clamped):
    args = f"{json.dumps(iso)}, {json.dumps(mn)}, {json.dumps(mx)}"
    assert call(RANGE, f"u431InRange({args})") is inside
    assert call(RANGE, f"u431Clamp({args})") == clamped


LABELS = ["u431Valid", "u431Parts", "u431Weekday", "U431_TEXT", "u431Head", "u431DayLabel", "u431MonthShift"]


@needs_node
def test_slovak_labels():
    assert call(LABELS, "u431Head(2026, 12)") == "december 2026"
    assert call(LABELS, "u431Head(2026, 2)") == "február 2026"
    assert call(LABELS, 'u431DayLabel("2026-12-03", "2026-12-15")') == "štvrtok, 3. december 2026"
    assert call(LABELS, 'u431DayLabel("2026-12-02", "2026-12-15")') == "streda, 2. december 2026"
    assert call(LABELS, 'u431DayLabel("2026-12-15", "2026-12-15")') == "utorok, 15. december 2026, dnes"
    assert call(LABELS, 'u431DayLabel("2026-12-13", "")') == "nedeľa, 13. december 2026"
    text = run_node("", ["U431_TEXT"], "console.log(JSON.stringify({r: U431_TEXT}));")["r"]
    assert text["weekdays"] == ["Po", "Ut", "St", "Št", "Pi", "So", "Ne"]
    assert text["prev"] == "Predchádzajúci mesiac" and text["next"] == "Nasledujúci mesiac" and text["grid"] == "Dátumy"
    assert text["hint"] == "Zadaj dátum ako 3.12.2026"
    assert len(text["months"]) == 12 and len(text["weekdayNames"]) == 7


@needs_node
@pytest.mark.parametrize("y,m,n,expected", [(2026, 12, 1, [2027, 1]), (2026, 1, -1, [2025, 12]), (2026, 6, 0, [2026, 6]), (2026, 11, 14, [2028, 1])])
def test_month_shift(y, m, n, expected):
    r = call(LABELS, f"u431MonthShift({y}, {m}, {n})")
    assert [r["y"], r["m"]] == expected


@needs_node
def test_format_uses_the_page_style():
    # the visible text is formatted by the page's own formatDateSk: same look as the tables
    assert call(["formatDateSk", "u431Format"], 'u431Format("2026-12-03")') == "03.12.2026"
    assert call(["formatDateSk", "u431Format"], 'u431Format("")') == ""


@needs_node
def test_the_month_arrows_stop_at_the_year_limits_without_a_throw():
    out = run_node("""
const u431 = { view: { y: 9999, m: 12 }, min: "", max: "" }; let rendered = 0; function u431Render() { rendered += 1; }
""", ["u431Valid", "u431Parts", "u431MonthShift", "u431Shift"], """
      u431Shift(1); const hi = { view: { ...u431.view }, rendered };
      u431.view = { y: 1000, m: 1 }; u431Shift(-1); const lo = { view: { ...u431.view }, rendered };
      u431.view = { y: 9999, m: 11 }; u431Shift(1);
      console.log(JSON.stringify({ hi, lo, last: { ...u431.view }, rendered }));
    """)
    assert out == {"hi": {"view": {"y": 9999, "m": 12}, "rendered": 0}, "lo": {"view": {"y": 1000, "m": 1}, "rendered": 0}, "last": {"y": 9999, "m": 12}, "rendered": 1}
