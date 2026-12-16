"""0.9.0 round 4, C: dates fail closed, explicit layouts (invented strings only). TODAY is fixed."""
from datetime import date

import pytest

from app import receipts as R

TODAY = date(2026, 12, 15)
BASE = {"date_text": "03.12.2026", "quantity_text": "27,19", "quantity_unit": "l", "unit_price_text": "1,659",
        "total_text": "45,11", "currency": "EUR", "country_printed": None, "city": None, "fuel_type": "Diesel"}
FUEL = "\nNafta 27,19 l 1,659 45,11 EUR"


def run(date_text, page=None, **kw):
    return R.interpret_receipt(dict(BASE, date_text=date_text, **kw), page if page is not None else "Datum " + date_text + FUEL, TODAY)


def codes(d):
    return [w["code"] for w in d["warnings"]]


@pytest.mark.parametrize("text", ["03.12. 14:32", "3.12. 10:11", "Datum: 03.12. 14:32", "03.12.10:11", "03. 12. 22.45.30", "03.12. 14.32",
                                  "03.12. 14h32", "03.12. 00:05", "03.12.", "03.12.14:32", "03.12.22h", "03.12.10.11"])
def test_a_yearless_date_never_borrows_the_hour_as_the_year(text):
    assert R.parse_date(text) == (None, "invalid")
    d = run(text)
    assert d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check" and "date_invalid" in codes(d)


@pytest.mark.parametrize("text,expected", [
    ("2026. 12. 03. 10:11", date(2026, 12, 3)), ("Datum: 2026. 12. 03. 14:32", date(2026, 12, 3)), ("2026. 12. 03. 14:32:05", date(2026, 12, 3)),
    ("2026. 12. 03.10:11", date(2026, 12, 3)), ("2026. 12. 25. 10:11", date(2026, 12, 25)), ("2026.12.03.", date(2026, 12, 3)),
    ("2026. 12. 03.", date(2026, 12, 3)), ("2026/12/03", date(2026, 12, 3)), ("2026.12.03", date(2026, 12, 3)), ("2026-12-03", date(2026, 12, 3)),
    ("03-12-2026", date(2026, 12, 3)), ("03 - 12 - 2026", date(2026, 12, 3)), ("3-12-2026", date(2026, 12, 3)), ("03-12-26", date(2026, 12, 3)),
    ("3.12.2026", date(2026, 12, 3)), ("03. 12. 2026", date(2026, 12, 3)), ("03/12/2026", date(2026, 12, 3)), ("03.12.26", date(2026, 12, 3)),
    ("03.12.2026 10:11", date(2026, 12, 3)), ("03.12.2026 14h32", date(2026, 12, 3)),
])
def test_explicit_layouts_parse_to_one_date(text, expected):
    assert R.parse_date(text) == (expected, "ok")


def test_the_hungarian_layout_with_a_dotted_time_is_ambiguous_not_wrong():
    assert R.parse_date("2026. 12. 03. 08.05.09") == (None, "ambiguous")


@pytest.mark.parametrize("text", ["03-12-2026 10.11.12", "03-12-26 10.11.12", "2026.12.03 10.11.12", "2026/12/03 10.11.12", "Dat.03.12.2026 10.11.12",
                                  "03.12.2026 10.12.15", "03.12.2026 15.12.26", "01.12.2026 - 03.12.2026", "01.12.2026-03.12.2026",
                                  "Predaj: 03-12-2026 Tlač: 05.12.2026", "Dat.03.12.2026 Fällig 17.12.2026", "2026.12.03. / 05.12.2026"])
def test_two_dates_or_a_date_and_a_dotted_time_are_ambiguous(text):
    assert R.parse_date(text) == (None, "ambiguous")


@pytest.mark.parametrize("text", ["3. decembra 2026 10.11.12", "3 Dec 2026 08.05.09", "03.12 10.11.12"])
def test_an_unsupported_layout_next_to_a_dotted_time_never_looks_safe(text):
    d = run(text)
    assert d["marks"]["date"] == "check"         # the time reads as a date of 2012 / 2009: old, so amber
    assert d["marks"]["date"] != "ok"


@pytest.mark.parametrize("text", ["03.12.2026 / 31.11.2026", "03.12.2026 2026-02-30", "03.12.2026 / 05.12.1999", "03.12.2026 / 05.12.2100",
                                  "03.12.2026 00.00.0000", "Datum 03.12.2026 / Tlač 31.11.2026"])
def test_an_unparseable_four_digit_second_date_makes_it_ambiguous(text):
    assert R.parse_date(text) == (None, "ambiguous")


@pytest.mark.parametrize("text", ["03.12.2026 10.45.12", "03.12.2026 14.61.15", "03.12.2026 10:12:15", "03.12.2026 10:11", "03.12.2026 03.12.",
                                  "03.12.2026\n14:32"])
def test_a_time_or_a_yearless_leftover_next_to_a_full_date_is_ignored(text):
    assert R.parse_date(text) == (date(2026, 12, 3), "ok")


@pytest.mark.parametrize("text", ["03.12.20 26", "03.12.20\n26 10:11", "03.12.20 14:32"])
def test_an_ocr_split_year_is_invalid(text):
    assert R.parse_date(text) == (None, "invalid")


@pytest.mark.parametrize("text", ["31.02.2026", "02/13/2026", "2026-13-01", "12.12.1999", "31.11.2026"])
def test_impossible_or_out_of_window_is_invalid(text):
    assert R.parse_date(text) == (None, "invalid")


@pytest.mark.parametrize("text", ["03 12 2026", "3. decembra 2026", "03 DEC 2026", "Datum", "hello"])
def test_unsupported_text_is_none_in_the_parser_and_date_invalid_in_the_draft(text):
    assert R.parse_date(text) == (None, "none")
    d = run(text)
    assert d["marks"]["date"] == "check" and codes(d) == ["date_invalid"] and d["reasons"]["date"] == "Dátum sa nepodarilo prečítať."


@pytest.mark.parametrize("sep", ["  ", " ", "\t", "  ", " "])
def test_parse_gets_the_normalised_string(sep):
    text = f"3.{sep}12.{sep}2026"
    d = run(text)
    assert d["fields"]["refuel_date"] == "2026-12-03" and d["marks"]["date"] == "ok" and d["warnings"] == []


@pytest.mark.parametrize("text,old", [("03.12.2025", False), ("10.11.2025", False), ("09.11.2025", True), ("03.12.2020", True), ("03.12.2010", True),
                                      ("03.12.2000", True), ("03.12.00", True), ("26.12.03", True)])
def test_a_date_more_than_400_days_old_is_amber_value_kept(text, old):
    d = run(text)
    assert (d["marks"]["date"] == "check") is old
    assert d["fields"]["refuel_date"] is not None
    assert ("date_old" in codes(d)) is old
    if old:
        assert d["warnings"][0]["text"] == "Dátum je starý, skontroluj ho." and d["reasons"]["date"] == "Dátum je starý."


def test_the_split_year_in_the_page_with_a_short_model_string_is_amber():
    d = run("03.12.20", "Datum 03.12.20 26" + FUEL)
    assert d["marks"]["date"] == "check"


@pytest.mark.parametrize("page_head,date_text", [
    ("Dátum predaja: 03.12.2026 10:12\nDátum tlače: 15.12.2026 08:00", "15.12.2026"),
    ("Dátum predaja: 03.12.2026 10:12\nSplatnosť: 17.12.2026", "17.12.2026"),
    ("Dátum predaja: 03.12.2026 10:12\nZmena: 02.12.2026", "02.12.2026"),
    ("Datum 03.12.2026 Fällig 17.12.2026", "17.12.2026"),
    ("Verkauf 03.12.2026\nDruck: 05.12.2026", "05.12.2026"),
    ("Sale 03.12.2026\nPrint date 05.12.2026", "05.12.2026"),   # round 4c: was `Printed 05.12.2026`; `printed` is a print label again since round 4d W2, this case keeps `Print date` as the `print` word
    ("Sale 03.12.2026\nDue 17.12.2026", "17.12.2026"),
    ("Sale 03.12.2026\nShift 05.12.2026", "05.12.2026"),
    ("Sale 03.12.2026\nVytlačené: 05.12.2026", "05.12.2026"),
    ("Sale 03.12.2026\nFälligkeit: 17.12.2026", "17.12.2026"),   # round 4c V1: a label on the line ABOVE no longer counts
])
def test_label_guard_on_the_page_makes_the_date_ambiguous(page_head, date_text):
    d = run(date_text, page_head + FUEL)
    assert d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check" and "date_ambiguous" in codes(d)


@pytest.mark.parametrize("date_text", ["Splatnosť: 17.12.2026", "Tlač 15.12.2026", "Fällig 17.12.2026", "Shift 05.12.2026"])
def test_label_guard_inside_the_date_text(date_text):
    d = run(date_text)
    assert d["marks"]["date"] == "check" and "date_ambiguous" in codes(d)


def test_label_guard_is_not_triggered_by_an_honest_header_or_a_later_label():
    page = "Dátum predaja: 03.12.2026 10:12\nDátum tlače: 15.12.2026 08:00" + FUEL
    d = run("03.12.2026", page)
    assert d["marks"]["date"] == "ok" and d["warnings"] == []
    d = run("03.12.2026", "Dátum 03.12.2026 Duel Station" + FUEL)
    assert d["marks"]["date"] == "ok"


def test_label_guard_when_the_same_date_also_stands_next_to_a_plain_word_stays_ok():
    page = "Predaj 03.12.2026\nTlač 03.12.2026" + FUEL
    assert run("03.12.2026", page)["marks"]["date"] == "ok"


def test_date_future_still_works_and_old_is_not_future():
    d = run("20.12.2026")
    assert d["marks"]["date"] == "check" and codes(d) == ["date_future"]


@pytest.mark.parametrize("text", ["10.45.12", "31.02.26", "99.99.99"])
def test_a_lone_two_digit_year_token_that_is_no_date_is_invalid_not_none(text):
    assert R.parse_date(text) == (None, "invalid")


def test_a_label_of_an_earlier_date_does_not_count_for_the_next_one():
    page = "Tlač 15.12.2026 Predaj 03.12.2026" + FUEL
    d = run("03.12.2026", page)
    assert d["marks"]["date"] == "ok" and d["warnings"] == []
