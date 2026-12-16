"""0.9.0 round 4c: the delta-review findings V1-V13 (invented strings only)."""
from datetime import date

import pytest

import r4_corpus as C
from app import receipts as R
from fake_mistral import Fake, PAGE_TEXT, RECEIPT
from test_scan_route import post, scan_on  # noqa: F401

TODAY = date(2026, 12, 15)
BASE = {"date_text": "03.12.2026", "quantity_text": "41,23", "quantity_unit": "l", "unit_price_text": "1,683", "total_text": "69,39",
        "currency": "EUR", "country_printed": "SK", "city": None, "fuel_type": "Diesel"}
FUEL = "Diesel 41,23 l 1,683 69,39 EUR\nIČ DPH SK2020123456\n"


def run(page, **kw):
    return R.interpret_receipt(dict(BASE, **kw), page, TODAY)


def codes(d):
    return [w["code"] for w in d["warnings"]]


def clean(d):
    return d["warnings"] == [] and set(d["marks"].values()) == {"ok"}


# ---- V1, V8, V5, V9: the label guard
def test_v1_a_label_on_the_line_above_does_not_reach_the_sale_date():
    assert clean(run("Dátum tlače\nDátum predaja 03.12.2026\n" + FUEL))


@pytest.mark.parametrize("page", ["Hotovosť 100,00\nZmena 31,61 EUR\n03.12.2026 14:32\n", "Schicht 2\n03.12.2026\n", "Shift 2\n03.12.2026\n",
                                  "Splatnosť\n03.12.2026\n", "Fällig:\n03.12.2026\n"])
def test_v8_a_label_on_an_earlier_line_never_counts(page):
    assert clean(run(page + FUEL))


@pytest.mark.parametrize("page,date_text", [("Dátum tlače 15.12.2026\n", "15.12.2026"), ("Splatnosť: 17.12.2026\n", "17.12.2026"), ("Zmena: 02.12.2026\n", "02.12.2026"),
                                            ("Schicht 05.12.2026\n", "05.12.2026"), ("Dátum predaja 03.12.2026 Dátum tlače 15.12.2026\n", "15.12.2026")])
def test_v1_a_real_label_on_the_same_line_is_still_ambiguous(page, date_text):
    d = run(page + FUEL, date_text=date_text)
    assert d["fields"]["refuel_date"] is None and "date_ambiguous" in codes(d)


def test_v1_one_line_with_two_dates_stays_ambiguous():
    assert R.parse_date("Dátum predaja 03.12.2026 Dátum tlače 15.12.2026") == (None, "ambiguous")


def test_v9_two_dates_before_the_label_do_not_hide_it():
    d = run("03.12.2026 04.12.2026 Tlač 15.12.2026\n" + FUEL, date_text="15.12.2026")
    assert d["fields"]["refuel_date"] is None and "date_ambiguous" in codes(d)


@pytest.mark.parametrize("head", ["Printed on recycled paper", "Drucker: Epson", "Shifts are 8 h", "Duel Station", "Printer 3"])
def test_v5_a_label_word_inside_a_longer_word_is_no_label(head):
    assert clean(run(head + " Dátum 03.12.2026\n" + FUEL))


# ---- V2, V4: currency
def test_v2_a_hallucinated_foreign_currency_does_not_block_the_page_currency():
    assert clean(run("Dátum 03.12.2026\n" + FUEL, currency="CZK"))


def test_v2_eur_and_kc_on_the_page_stay_amber_and_no_currency_stays_missing():
    d = run("Dátum 03.12.2026\n" + FUEL + "190,33 Kč\n", currency="PLN")
    assert d["marks"]["total"] == "check" and d["fields"]["total_price_eur"] == 69.39
    d = run("Dátum 03.12.2026\nDiesel 41,23 l 1,683 69,39\nIČ DPH SK2020123456\n", currency="PLN")
    assert "currency_missing" in codes(d) and d["marks"]["total"] == "check"


def test_v4_an_unknown_three_letter_code_never_reaches_a_code_or_a_text():
    assert R.norm_currency("ABC") == (None, False) and R.norm_currency("CHF") == ("CHF", True)
    d = run("Dátum 03.12.2026\nDiesel 41,23 l 1,683 69,39 DPH\n", currency="ABC")
    blob = repr(d["warnings"]) + repr(d["reasons"]) + repr(d["seen"])
    assert "ABC" not in blob and "DPH" not in blob and "currency_missing" in codes(d)


# ---- V3, V10: whole-number evidence and invisible characters
@pytest.mark.parametrize("printed", ["12", "03", "2026", "123", "905", "456"])
def test_v3_a_number_inside_a_date_or_phone_number_is_no_evidence(printed):
    assert R.evidence(printed, "Dátum 2026-12-03 14:32 tel. 905-123-456 fax 02/456", "number") is False


@pytest.mark.parametrize("printed,page", [("41,23", "x -41,23 l"), ("41,23", "41,23- EUR"), ("27,19", "Diesel-27,19"), ("27,19", "27,19-30,00"),
                                           ("41", "Diesel 41 l")])
def test_v3_controls_stay_evidence(printed, page):
    assert R.evidence(printed, page, "number") is True


def test_v10_a_zero_width_character_between_the_minus_and_the_number():
    for ch in ("​", "‌", "‍", "⁠", "﻿", "­"):
        assert R.ocr_sign("45,11", f"Spolu -{ch}45,11 EUR") == "negative"
    assert R.norm_page("a​b­c﻿d‮e") == "abcde"


# ---- V7: dash-only table cells are no sign
@pytest.mark.parametrize("row", ["| Diesel | 41,23 l | 1,683 | 69,39 EUR | - |", "| Diesel | 41,23 l | 1,683 | - | 69,39 EUR |", "| - | Diesel | 41,23 l | 1,683 | 69,39 EUR |",
                                  "| Diesel | 41,23 l | 1,683 | 69,39 EUR | — |", "| Diesel | 41,23 l | 1,683 | 69,39 EUR | − |", "| Diesel | 41,23 l | 1,683 | 69,39 EUR | -",
                                  "| Diesel | 41,23 l | 1,683 | 69,39 EUR | -- |", "| Diesel | 41,23 l | 1,683 | 69,39 EUR |  |"])
def test_v7_a_dash_cell_blanks_nothing(row):
    assert clean(run("Dátum 03.12.2026\n" + row + "\nIČ DPH SK2020123456\n"))


def test_v7_other_rows_and_the_separator_are_no_sign():
    assert R.ocr_sign("2,00", "| Zľava | - |\n|:--|:--|\n| Spolu | 2,00 |") == "positive"
    assert R.ocr_sign("45,11", "|---|---|\n| Spolu | 45,11 |") == "positive"


@pytest.mark.parametrize("line", ["Spolu 45,11 EUR -", "Spolu 45,11 -", "| Spolu | -45,11 | EUR |", "| Spolu | 45,11 | - EUR"])
def test_v7_pinned_negatives_stay(line):
    assert R.ocr_sign("45,11", line) == ("negative" if "- EUR" not in line or True else "positive")


# ---- V11: tolerance cap
def test_v11_integer_looking_numbers_do_not_widen_the_tolerance_without_limit():
    assert R.resolve_numbers("41", "2", "70")["status"] == "nofit"
    assert R.tolerance_for(70.0, 0, 0, 0, q=41.0, p=2.0) <= 0.5 + 1e-9 or R.tolerance_for(70.0, 0, 0, 0, q=41.0, p=2.0) == max(0.05, 0.003 * 70)
    assert R.resolve_numbers("48,73", "1,60", "78,21")["status"] == "fit"
    assert R.resolve_numbers("12,3", "1,659", "20,47")["status"] == "fit"


# ---- V12: the cap through the route, a bound that cannot flake
def test_v12_forty_one_receipts_are_refused_before_any_draft_is_built(client, scan_on, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("build_draft must not run")
    monkeypatch.setattr(R, "build_draft", boom)
    scan_on(Fake([(PAGE_TEXT, [RECEIPT] * 41, 0)]))
    r = post(client)
    assert r.status_code == 422 and r.json() == {"detail": "Bločkov je príliš veľa, rozdeľ sken."}


def test_v12_the_sign_check_looks_at_a_bounded_number_of_occurrences(monkeypatch):
    calls = []
    real = R._sign_at
    monkeypatch.setattr(R, "_sign_at", lambda *a: calls.append(1) or real(*a))
    R.ocr_sign("1", "05.03.2026 " + "1 " * 9990)
    assert len(calls) <= R.SIGN_MAX_OCCURRENCES


# ---- V6: country scans once per page
def test_v6_the_country_tables_are_scanned_once_per_page(monkeypatch):
    page = "Unique page for the cache test 41\n" + FUEL
    calls = []
    real = R.country_in_text
    monkeypatch.setattr(R, "country_in_text", lambda iso, text: calls.append(iso) or real(iso, text))
    for _ in range(40):
        run(page)
    assert len(calls) <= 40, len(calls)


# ---- V13: ten more honest shapes
@pytest.mark.parametrize("name,page,kw", C.HONEST_V13, ids=[h[0] for h in C.HONEST_V13])
def test_v13_honest_shape_is_all_ok(name, page, kw):
    d = R.interpret_receipt(dict(C.HONEST_RAW, **kw), page, TODAY, 1)
    assert clean(d), (d["marks"], d["warnings"])


def test_v13_known_limit_the_slovak_word_si_in_capitals_is_a_slovenian_token_and_stays_amber():
    """FOUND by the V13 pages and left as a known limit (fail-safe, frozen vocabulary): `NECHAJTE SI BLOČEK` in capitals reads as the
    standalone ISO token SI, so the page shows two countries and the country is amber."""
    d = R.interpret_receipt(dict(C.HONEST_RAW), "NECHAJTE SI BLOČEK\nDIESEL 41,23 L X 1,683 69,39 EUR\nDÁTUM: 03.12.2026\nIČ DPH SK2020123456 SLOVENSKO", TODAY, 1)
    assert "country_uncertain" in codes(d)


# ---- mutation-check additions
def test_v9_only_text_after_the_last_date_token_counts_as_the_label_context():
    assert R.date_label_guard("15.12.2026", "03.12.2026 Tlač 04.12.2026 15.12.2026\n") is False
    assert R.date_label_guard("15.12.2026", "03.12.2026 04.12.2026 Tlač 15.12.2026\n") is True


def test_v7_a_markdown_separator_row_stays_untouched():
    assert "~" not in R.norm_page("| a | b |\n|---|---|\n| 1 | 2 |")
    assert R.norm_page("| a | - |").count("~") == 1
