"""0.9.1 round 6: role evidence for the discount and the paid amount (structure, no words), a model-independent backstop from
negative amounts, schema tolerance, slip rule. INVENTED receipts only."""
import json

import pytest

from app import receipts as R
from fake_mistral import RECEIPT
from test_r5 import BASE, R1, R1_MODEL, TAIL, TODAY, codes, confirmed, page, run, total


def reason(d):
    return d["reasons"].get("total", "")


# ---- 1. role evidence: the probes of the review, literally
def test_probe_a_swapped_discount_and_paid_fields_are_never_calm():
    d = run(page("Zľava 5,00", "Cena celkom 75,00 EUR"), discount_text="75,00", paid_text="5,00")
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]            # round 7b: roles fail, P < D is not plausible: T, amber
    assert all(x in reason(d) for x in ("80,00", "75,00", "5,00"))


def test_probe_b_the_vat_base_as_paid_amount_on_a_receipt_paid_at_the_fuel_price_is_never_calm():
    d = run(page("Zľava za body 5,00", "Základ 75,00", "Cena celkom 80,00 EUR"), discount_text="5,00", paid_text="75,00")
    assert total(d) == (75.0, "check") and codes(d) == ["discount_check"] and "poloha sa nedala overiť" in reason(d)


VAT_PAGE = "Dátum: 03.12.2026\nDiesel 50.000 L 1.800 90.00 EUR\n23%  73.17  16.83 EUR  90.00 EUR\n" + TAIL


def test_probe_c_vat_row_amounts_as_discount_and_paid_are_never_calm():
    d = run(VAT_PAGE, quantity_text="50.000", unit_price_text="1.800", total_text="90.00", discount_text="16.83", paid_text="73.17")
    assert total(d) == (73.17, "check") and codes(d) == ["discount_check"] and all(x in reason(d) for x in ("90,00", "16,83", "73,17"))


def test_the_discount_line_must_come_before_the_paid_line():
    d = run(page("Cena celkom 75,00 EUR", "Zľava -5,00"), discount_text="-5,00", paid_text="75,00")
    assert total(d) == (75.0, "check") and codes(d) == ["discount_check"] and "poloha sa nedala overiť" in reason(d)


def test_a_paid_zero_is_no_paid_amount():
    d = run(page("Zľava -5,00", "Cena celkom 75,00 EUR", "Vrátiť 0,00"), discount_text="-5,00", paid_text="0,00")
    assert total(d) == (75.0, "check") and "nie je jasne" in reason(d)


def test_a_line_with_two_amounts_is_not_a_role_line():
    d = run(page("Zľava -5,00 Káva 2,50", "Cena celkom 75,00 EUR"), discount_text="-5,00", paid_text="75,00")
    assert total(d) == (75.0, "check") and "poloha sa nedala overiť" in reason(d)


def test_the_pre_discount_price_printed_again_after_the_fuel_line_contradicts_the_paid_amount():
    d = run(page("Zľava -5,00", "Medzisúčet 80,00 EUR", "Cena celkom 75,00 EUR"), discount_text="-5,00", paid_text="75,00")
    assert total(d)[1] == "check"


def test_exact_cents_the_old_tolerance_is_gone():
    assert "iná suma" in R.settle_discount(80.0, 5.0, True, 75.02)["reason"] and R.settle_discount(80.0, 5.0, True, 75.02)["total"] == 75.0
    assert R.settle_discount(80.0, 5.0, True, 75.0, roles=True)["reason"] == confirmed("80,00", "5,00", "75,00")
    assert R.settle_discount(80.0, 5.0, True, 75.0 + 1e-12, roles=True)["reason"] == confirmed("80,00", "5,00", "75,00")          # float noise only
    d = run(page("Zľava -5,00", "Cena celkom 75,02 EUR"), discount_text="-5,00", paid_text="75,02")
    assert total(d) == (75.0, "check") and "75,02" in reason(d)


def test_a_one_cent_rounding_difference_is_amber_now():
    text = "Dátum: 03.12.2026\nDiesel 41,23 l 1,683 69,39 EUR\nZľava -3,47\nCena celkom: 65,91 EUR\n" + TAIL
    d = run(text, quantity_text="41,23", unit_price_text="1,683", total_text="69,39", discount_text="3,47", paid_text="65,91")
    assert total(d) == (65.92, "check")


def test_the_owner_shape_is_the_paid_price_but_amber_with_the_numbers():
    d = R.interpret_receipt(dict(R1_MODEL), R1, TODAY)
    assert total(d) == (70.2, "check") and d["reasons"]["total"] == confirmed("78,20", "8,00", "70,20")


# ---- 2. the model-independent backstop (page numbers and their sign only)
BACK = page("Úprava ceny -5,00", "Cena celkom 75,00 EUR", "Zľava za body 0,00")


@pytest.mark.parametrize("kw", [dict(discount_text="0,00", paid_text=None), dict(discount_text=None, paid_text=None), dict(discount_text="0,00", paid_text="75,00")])
def test_probe_the_model_names_nothing_but_the_page_has_a_negative_amount(kw):
    d = run(BACK, **kw)
    assert total(d) == (75.0, "check") and "discount_check" in codes(d) and all(x in reason(d) for x in ("80,00", "5,00", "75,00"))


def test_backstop_keeps_the_fuel_price_when_the_net_amount_is_not_on_the_page():
    d = run(page("Úprava ceny -5,00"), discount_text=None, paid_text=None)
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"] and "5,00" in reason(d)


def test_the_old_calm_assertion_is_reversed_for_the_owner_shape():
    d = R.interpret_receipt(dict(R1_MODEL, discount_text=None, paid_text=None), R1, TODAY)
    assert total(d) == (70.2, "check") and "discount_check" in codes(d)


@pytest.mark.parametrize("lines", [["Vrátiť 0,00"], ["Zľava za body -0,00"], ["Zľava za body 0,00"], ["Body 40", "Počiatočný zostatok: 1 000"], []])
def test_backstop_ignores_zero_amounts_and_integers(lines):
    d = run(page(*lines))
    assert total(d) == (80.0, "ok") and d["warnings"] == []


def test_backstop_does_not_apply_to_a_refund():
    d = run("STORNO\n" + page("Zľava -5,00"))
    assert "refund_wording" in codes(d) and "discount_check" not in codes(d)


def test_a_negative_amount_above_the_fuel_line_does_not_count():
    d = run("Dátum: 03.12.2026\nPoukaz -5,00\nDiesel 40,00 l 2,000 80,00 EUR\n" + TAIL)
    assert total(d) == (80.0, "ok") and d["warnings"] == []


# ---- 3. schema tolerance
def test_a_reply_without_only_the_two_new_keys_still_gives_drafts():
    item = {k: v for k, v in RECEIPT.items() if k not in ("discount_text", "paid_text")}
    receipts, _ = R.parse_extraction(json.dumps({"receipts": [item], "non_fuel_count": 0}))
    assert receipts[0]["discount_text"] is None and receipts[0]["paid_text"] is None
    receipts, _ = R.parse_extraction(json.dumps({"receipts": [dict(item, paid_text="75,00")], "non_fuel_count": 0}))
    assert receipts[0]["paid_text"] == "75,00" and receipts[0]["discount_text"] is None


@pytest.mark.parametrize("key", ["date_text", "total_text", "currency", "fuel_type"])
def test_any_other_missing_key_is_still_a_schema_error(key):
    item = {k: v for k, v in RECEIPT.items() if k != key}
    with pytest.raises(R.SchemaError):
        R.parse_extraction(json.dumps({"receipts": [item], "non_fuel_count": 0}))


def test_a_wrong_type_in_a_new_key_is_a_schema_error():
    with pytest.raises(R.SchemaError):
        R.parse_extraction(json.dumps({"receipts": [dict(RECEIPT, paid_text=75)], "non_fuel_count": 0}))


# ---- 4. the slip rule
def _draft(liters, total_value, unit_price_text=None, reason_text=None):
    marks = {"total": "ok"}
    reasons = {}
    if reason_text:
        marks["total"], reasons["total"] = "check", reason_text
    return {"fields": {"liters": liters, "total_price_eur": total_value}, "seen": {"unit_price_text": unit_price_text},
            "marks": marks, "reasons": reasons, "warnings": []}


def test_slip_rule_needs_no_unit_price():
    fuel, genuine = _draft(40.0, 80.0, "2,000"), _draft(None, 80.0, "2,000")
    R.mark_slip_duplicates([fuel, genuine])
    assert genuine["warnings"] == [] and genuine["marks"]["total"] == "ok"
    slip = _draft(None, 80.0)
    R.mark_slip_duplicates([fuel, slip])
    assert [w["code"] for w in slip["warnings"]] == ["slip_duplicate"] and slip["marks"]["total"] == "check"
    assert slip["reasons"]["total"] == "Možný duplikát potvrdenky z terminálu."


def test_slip_rule_keeps_an_earlier_reason():
    fuel, slip = _draft(40.0, 80.0, "2,000"), _draft(None, 80.0, None, "Výpočet litre × cena sa nedal skontrolovať.")
    R.mark_slip_duplicates([fuel, slip])
    assert slip["reasons"]["total"] == "Výpočet litre × cena sa nedal skontrolovať." and [w["code"] for w in slip["warnings"]] == ["slip_duplicate"]


# ---- 5. a non-EUR page with a discount: no discount_check without a total
def test_a_foreign_currency_page_with_a_discount_has_no_discount_check():
    text = "Dátum: 03.12.2026\nDiesel 40,00 l 2,000 80,00 CHF\nZľava -5,00\nCena celkom 70,00 CHF\n" + TAIL
    d = run(text, currency="CHF", discount_text="-5,00", paid_text="70,00")
    assert d["fields"]["total_price_eur"] is None and "discount_check" not in codes(d) and "currency_CHF" in codes(d)


# ---- 6. test gaps of the review
def test_cent_tolerance_is_narrow():
    assert total(run(page("Cena celkom 79,60 EUR"), paid_text="79,60")) == (79.6, "check")      # 0.4 lower: amber
    assert total(run(page("Cena celkom 79,99 EUR"), paid_text="79,99")) == (80.0, "ok")         # one cent lower: rounding, unchanged


def test_a_discount_not_smaller_than_the_fuel_price_with_the_paid_amount_known():
    d = run(page("Zľava -90,00", "Cena celkom 75,00 EUR"), discount_text="90,00", paid_text="75,00")
    # 0.9.2: D >= T is no discount of the fuel line (as if none was named); the paid amount below the fuel price still decides: amber, paid price
    assert total(d) == (75.0, "check") and codes(d) == ["discount_check"] and "nižšia" in reason(d) and "nie je menšia" not in reason(d)


def test_an_unreadable_discount_number_is_amber_and_keeps_the_fuel_price():
    d = run(page("Zľava -1.100", "Cena celkom 75,00 EUR"), discount_text="1.100", paid_text="75,00")
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]


def test_i_the_exact_outcomes():
    for dtext, line in (("90,00", "Zľava 90,00"), ("-0,00", "Zľava -0,00")):
        d = run(page(line, "Cena celkom: 75,00 EUR"), discount_text=dtext, paid_text="75,00")
        assert total(d) == (75.0, "check") and codes(d) == ["discount_check"] and "nižšia" in reason(d)      # 0.9.2: 90,00 >= 80,00 is treated like the zero discount


# ---- round 7: a discount-touched total is NEVER calm (Codex's two inputs and the probes)
CODEX1 = "Dátum: 03.12.2026\nDiesel 50,00 l 2,000 100,00 EUR\nDPH 20%\nDaň: 16,67 EUR\nZáklad: 83,33 EUR\n" + TAIL
CODEX2 = "Dátum: 03.12.2026\nDiesel 50,00 l 2,000 100,00 EUR\nZľava -10,00\nMedzisúčet: 90,00\nVernostná zľava -5,00\nCena celkom: 85,00 EUR\n" + TAIL


def test_round7_codex_blocker_1_vat_amounts_as_discount_and_paid_are_not_calm():
    d = run(CODEX1, quantity_text="50,00", unit_price_text="2,000", total_text="100,00", discount_text="16,67", paid_text="83,33")
    assert total(d) == (83.33, "check") and codes(d) == ["discount_check"]


def test_round7_codex_blocker_2_the_subtotal_as_paid_amount_is_not_calm():
    d = run(CODEX2, quantity_text="50,00", unit_price_text="2,000", total_text="100,00", discount_text="-10,00", paid_text="90,00")
    assert total(d) == (90.0, "check") and codes(d) == ["discount_check"]


def test_round7_no_discount_touched_path_is_ever_ok():
    for kw, text in ((dict(discount_text="-5,00", paid_text="75,00"), page("Zľava -5,00", "Cena celkom 75,00 EUR")),
                     (dict(discount_text="5,00", paid_text="75,00"), page("Zľava 5,00", "Cena celkom 75,00 EUR")),
                     (dict(discount_text=None, paid_text=None), page("Úprava ceny -5,00")),
                     (dict(discount_text=None, paid_text="75,00"), page("Cena celkom 75,00 EUR"))):
        d = run(text, **kw)
        assert d["marks"]["total"] == "check" and "discount_check" in codes(d) and d["reasons"]["total"], kw


# ---- round 7: robustness of the number scan
import time  # noqa: E402


def test_a_huge_page_line_and_a_400_digit_token_never_break_the_draft():
    long_line = "9" * 20000
    token = "9" * 400 + ",00"
    for extra in (long_line, token, "Zľava -" + token, "Cena celkom " + token + " EUR"):
        d = run(page("Zľava -5,00", extra, "Cena celkom 75,00 EUR"), discount_text="-5,00", paid_text="75,00")
        assert d["fields"]["total_price_eur"] is not None and d["marks"]["total"] == "check", extra[:10]


def test_a_400_digit_model_amount_is_unreadable_and_amber():
    token = "9" * 400 + ",00"
    d = run(page("Zľava -" + token), discount_text="-" + token, paid_text=None)
    assert d["marks"]["total"] == "check" and d["fields"]["total_price_eur"] == 80.0
    assert R._cents(float("inf")) is None and R._cents(float("nan")) is None and R._cents(1e30) is None and R._cents(75.0) == 7500
    assert R.settle_discount(80.0, 5.0, True, float("inf"))["reason"] == "Na bločku je zľava, zaplatená suma nie je jasne vytlačená."


def test_the_percent_pattern_has_a_left_guard():
    assert R._PERCENT.search("12.5%") and R._PERCENT.search("x 23%")
    assert R._PERCENT.sub(" ", "9" * 40 + "%") == "9" * 40 + "%"          # a 40-digit run is no percentage (no quadratic scan)


def test_the_line_scan_runs_once_per_page_not_once_per_receipt(monkeypatch):
    calls = []
    real = R._AMOUNT.finditer
    text = page("Zľava -5,00 unique line 71", "Cena celkom 75,00 EUR")
    class Spy:
        def finditer(self, line):
            calls.append(1)
            return real(line)
    monkeypatch.setattr(R, "_AMOUNT", Spy())
    for _ in range(30):
        run(text, discount_text="-5,00", paid_text="75,00")
    assert len(calls) <= 12, len(calls)          # one pass over the lines of the page, then the memo answers


def test_the_scan_limits_are_structural_not_timing():
    short, long_line = "Cena 5,00 EUR", "Cena 5,00 EUR " + "x " * 120
    amounts = R._line_amounts(short + "\n" + long_line + "\n" + "1234567890123456,00 EUR\n1234567890123,00 EUR")
    assert [len(items) for items in amounts] == [1, 0, 0, 1]


# ---- round 8
def test_r8_settle_discount_defaults_to_the_cautious_wording():
    assert "poloha sa nedala overiť" in R.settle_discount(80.0, 5.0, True, 75.0)["reason"]
    assert R.settle_discount(80.0, 5.0, True, 75.0, roles=True)["reason"] == confirmed("80,00", "5,00", "75,00")


def test_r8_backstop_without_a_fuel_line_scans_the_whole_page():
    merged = "Diesel 50,00 l 2,000 100,00 EUR " + "x " * 120                 # one long merged line: no line holds the fuel price alone
    text = "Dátum: 03.12.2026\n" + merged + "\nÚprava ceny -10,00\nCena celkom: 90,00 EUR\n" + TAIL
    d = run(text, quantity_text="50,00", unit_price_text="2,000", total_text="100,00", discount_text=None, paid_text=None)
    assert d["marks"]["total"] == "check" and "discount_check" in codes(d) and d["fields"]["total_price_eur"] in (100.0, 90.0)
    assert R.negative_adjustments("Cena 100,00 EUR " + "x " * 120 + "\nZľava -10,00", 100.0) == [10.0]
    assert R.negative_adjustments("Vrátiť -0,00\nZľava 5,00", 100.0) == []


# invariant cases: too_many, currency conflict, two receipts on one page, two discounts with a subtotal
def test_r8_invariant_on_a_too_many_page():
    text = page("Zľava -5,00", "Cena celkom: 75,00 EUR") + "80,00 " * 60
    d = run(text, discount_text="-5,00", paid_text="75,00")
    assert d["marks"]["total"] != "ok"


def test_r8_invariant_on_a_currency_conflict_page():
    d = run(page("Zľava -5,00", "Cena celkom: 75,00 EUR", "Kurz 25,00 Kč"), discount_text="-5,00", paid_text="75,00")
    assert d["marks"]["total"] == "check" and "currency_conflict" in codes(d)


def test_r8_invariant_with_two_receipts_on_one_page():
    text = (page("Zľava -5,00", "Cena celkom: 75,00 EUR") + "---\nDátum: 05.12.2026\nDiesel 30,00 l 1,700 51,00 EUR\nZľava -1,00\nCena celkom: 50,00 EUR\n" + TAIL)
    first = R.interpret_receipt(dict(BASE, discount_text="-5,00", paid_text="75,00"), text, TODAY, 2)
    second = R.interpret_receipt(dict(BASE, date_text="05.12.2026", quantity_text="30,00", unit_price_text="1,700", total_text="51,00",
                                      discount_text="-1,00", paid_text="50,00"), text, TODAY, 2)
    assert first["marks"]["total"] == "check" and second["marks"]["total"] == "check"


def test_r8_invariant_two_discount_lines_with_a_subtotal():
    text = ("Dátum: 03.12.2026\nDiesel 50,00 l 2,000 100,00 EUR\nZľava -10,00\nMedzisúčet: 90,00\nVernostná zľava -5,00\nCena celkom: 85,00 EUR\n" + TAIL)
    for paid in ("90,00", "85,00"):
        d = run(text, quantity_text="50,00", unit_price_text="2,000", total_text="100,00", discount_text="-10,00", paid_text=paid)
        assert d["marks"]["total"] == "check" and "discount_check" in codes(d)
