"""0.9.0 round 4, B: refund wording on the page (a frozen lexicon, amber but values stay)."""
from datetime import date

import pytest

from app import receipts as R

TODAY = date(2026, 12, 15)
BASE = {"date_text": "05.03.2026", "quantity_text": "27,19", "quantity_unit": "l", "unit_price_text": "1,659",
        "total_text": "45,11", "currency": "EUR", "country_printed": None, "city": None, "fuel_type": "Diesel"}
BODY = "05.03.2026\nDiesel 27,19 l\nCena 1,659 EUR/l\nSpolu 45,11 EUR"

WORDS = ["STORNO BLOČKU\nVrátenie tovaru", "Dobropis č. 123", "Dobropis / Vratka", "STORNO účenky", "Gutschrift", "STORNO / Rückerstattung",
         "NOTA DI CREDITO\nRESO", "Storno scontrino", "REFUND", "Credit note / Reversal", "VOID TRANSACTION", "STORNIERT", "ANNULLATO",
         "RIMBORSO", "Retoure", "CANCELLED", "Canceled", "ZRUŠENÉ", "cancel", "*** STORNO ***", "Zrušený doklad", "Vratenie tovaru"]


@pytest.mark.parametrize("word", WORDS)
def test_refund_wording_makes_date_and_amounts_amber_values_stay(word):
    d = R.interpret_receipt(dict(BASE), word + "\n" + BODY, TODAY)
    assert [d["marks"][k] for k in ("date", "liters", "unit_price", "total")] == ["check"] * 4
    assert d["marks"]["country"] == "ok"
    assert d["fields"]["liters"] == 27.19 and d["fields"]["total_price_eur"] == 45.11 and d["fields"]["refuel_date"] == "2026-03-05"
    assert [w["code"] for w in d["warnings"]] == ["refund_wording"]
    assert d["warnings"][0]["text"] == "Na bločku je storno alebo vrátenie, skontroluj ho."
    assert d["reasons"]["total"] == "Na bločku je storno alebo vrátenie."


def test_a_cr_after_an_amount_is_a_refund():
    d = R.interpret_receipt(dict(BASE), BODY.replace("45,11 EUR", "45,11 CR"), TODAY)
    assert "refund_wording" in [w["code"] for w in d["warnings"]]


@pytest.mark.parametrize("extra", ["Rabatt -2,00", "Credit card", "Kreditkarte", "Avoid the queue", "Cancellation policy at the desk", "SCR 12", "CRM",
                                    "Void", "Creditor", "Platba kartou", "Vratný obal"][:6] + ["Cr"])
def test_ordinary_words_and_a_discount_line_do_not_trigger(extra):
    d = R.interpret_receipt(dict(BASE), extra + "\n" + BODY, TODAY)
    assert d["warnings"] == [] and d["marks"]["total"] == "ok", extra


def test_discount_line_is_not_a_refund_and_not_a_sign_of_the_total():
    d = R.interpret_receipt(dict(BASE), BODY + "\nRabatt -2,00", TODAY)
    # round 6: still no refund and the discount is no sign of the total, but a negative amount after the fuel line makes the total amber
    assert [w["code"] for w in d["warnings"]] == ["discount_check"] and d["marks"]["total"] == "check" and d["marks"]["liters"] == "ok"
    assert d["fields"]["total_price_eur"] is not None


def test_void_and_cancel_are_whole_words_only():
    assert R.refund_wording("VOID 12") and R.refund_wording("Order cancelled") and R.refund_wording("canceled")
    assert not R.refund_wording("avoid") and not R.refund_wording("voidance") and not R.refund_wording("cancellation")


def test_the_lexicon_is_matched_folded_and_on_the_normalised_page():
    assert R.refund_wording("*STORNO*") and R.refund_wording("RÜCKERSTATTUNG") and R.refund_wording("Vrátenie  \n tovaru")
    assert R.refund_wording("Vrátenie tovaru")


def test_a_missing_value_stays_missing_not_check():
    d = R.interpret_receipt(dict(BASE, date_text=None), "STORNO\n" + BODY, TODAY)
    assert d["marks"]["date"] == "missing"


def test_a_signed_refund_with_storno_gives_only_the_negative_warning():
    d = R.interpret_receipt(dict(BASE), "STORNO\n05.03.2026\nDiesel -27,19 l\nCena -1,659 EUR/l\nSpolu -45,11 EUR", TODAY)
    assert [w["code"] for w in d["warnings"]] == ["negative_amount"]
