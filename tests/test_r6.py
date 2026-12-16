"""0.9.1 round 6: role evidence for the discount and the paid amount (structure, no words), a model-independent backstop from
negative amounts, schema tolerance, slip rule. INVENTED receipts only."""
import json

import pytest

from app import receipts as R
from fake_mistral import RECEIPT
from test_r5 import BASE, R1, R1_MODEL, TAIL, TODAY, codes, page, run, total


def reason(d):
    return d["reasons"].get("total", "")


# ---- 1. role evidence: the probes of the review, literally
def test_probe_a_swapped_discount_and_paid_fields_are_never_calm():
    d = run(page("Zľava 5,00", "Cena celkom 75,00 EUR"), discount_text="75,00", paid_text="5,00")
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]
    assert all(x in reason(d) for x in ("80,00", "75,00", "5,00"))


def test_probe_b_the_vat_base_as_paid_amount_on_a_receipt_paid_at_the_fuel_price_is_never_calm():
    d = run(page("Zľava za body 5,00", "Základ 75,00", "Cena celkom 80,00 EUR"), discount_text="5,00", paid_text="75,00")
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]


VAT_PAGE = "Dátum: 03.12.2026\nDiesel 50.000 L 1.800 90.00 EUR\n23%  73.17  16.83 EUR  90.00 EUR\n" + TAIL


def test_probe_c_vat_row_amounts_as_discount_and_paid_are_never_calm():
    d = run(VAT_PAGE, quantity_text="50.000", unit_price_text="1.800", total_text="90.00", discount_text="16.83", paid_text="73.17")
    assert total(d) == (90.0, "check") and codes(d) == ["discount_check"] and all(x in reason(d) for x in ("90,00", "16,83", "73,17"))


def test_the_discount_line_must_come_before_the_paid_line():
    d = run(page("Cena celkom 75,00 EUR", "Zľava -5,00"), discount_text="-5,00", paid_text="75,00")
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]


def test_a_paid_zero_is_no_paid_amount():
    d = run(page("Zľava -5,00", "Cena celkom 75,00 EUR", "Vrátiť 0,00"), discount_text="-5,00", paid_text="0,00")
    assert total(d) == (75.0, "check") and "nie je jasne" in reason(d)


def test_a_line_with_two_amounts_is_not_a_role_line():
    d = run(page("Zľava -5,00 Káva 2,50", "Cena celkom 75,00 EUR"), discount_text="-5,00", paid_text="75,00")
    assert total(d) == (80.0, "check")


def test_the_pre_discount_price_printed_again_after_the_fuel_line_contradicts_the_paid_amount():
    d = run(page("Zľava -5,00", "Medzisúčet 80,00 EUR", "Cena celkom 75,00 EUR"), discount_text="-5,00", paid_text="75,00")
    assert total(d)[1] == "check"


def test_exact_cents_the_old_tolerance_is_gone():
    assert R.settle_discount(80.0, 5.0, True, 75.02)["ok"] is False
    assert R.settle_discount(80.0, 5.0, True, 75.0)["ok"] is True
    assert R.settle_discount(80.0, 5.0, True, 75.0 + 1e-12)["ok"] is True          # float noise only
    d = run(page("Zľava -5,00", "Cena celkom 75,02 EUR"), discount_text="-5,00", paid_text="75,02")
    assert total(d) == (75.0, "check") and "75,02" in reason(d)


def test_a_one_cent_rounding_difference_is_amber_now():
    text = "Dátum: 03.12.2026\nDiesel 41,23 l 1,683 69,39 EUR\nZľava -3,47\nCena celkom: 65,91 EUR\n" + TAIL
    d = run(text, quantity_text="41,23", unit_price_text="1,683", total_text="69,39", discount_text="3,47", paid_text="65,91")
    assert total(d) == (65.92, "check")


def test_the_honest_owner_shape_still_gets_ok():
    assert total(R.interpret_receipt(dict(R1_MODEL), R1, TODAY)) == (70.2, "ok")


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
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"] and "90,00" in reason(d) and "80,00" in reason(d)


def test_an_unreadable_discount_number_is_amber_and_keeps_the_fuel_price():
    d = run(page("Zľava -1.100", "Cena celkom 75,00 EUR"), discount_text="1.100", paid_text="75,00")
    assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]


def test_i_the_exact_outcomes():
    for dtext, line in (("90,00", "Zľava 90,00"), ("-0,00", "Zľava -0,00")):
        d = run(page(line, "Cena celkom: 75,00 EUR"), discount_text=dtext, paid_text="75,00")
        if dtext == "90,00":
            assert total(d) == (80.0, "check") and codes(d) == ["discount_check"]
        else:
            assert total(d) == (75.0, "check") and codes(d) == ["discount_check"] and "nižšia" in reason(d)
