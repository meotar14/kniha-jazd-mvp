"""0.9.2 backend (reduced in 0.9.3): a plain receipt stays calm whatever stale `discount_text` the reply carries (the model is
no longer asked for it and the key is ignored). INVENTED receipts only."""
import pytest

from app import receipts as R
from test_r5 import BASE, TODAY, codes, total

PLAIN = ("Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 90.00 EUR\nCena celkom 90.00 EUR\nPlatba kartou 90.00 EUR\n"
         "DPH 23%  Základ 73.17  DPH 16.83\nIČ DPH SK2020123456\n")
PLAIN_MODEL = dict(BASE, quantity_text="50.000", unit_price_text="1.800", total_text="90.00")


def run(text, **kw):
    return R.interpret_receipt(dict(PLAIN_MODEL, **kw), text, TODAY)


@pytest.mark.parametrize("dtext", [None, "90.00", "16.83", "73.17", "0,00", "", "100.00"])
@pytest.mark.parametrize("ptext", [None, "90.00", "100.00"])
def test_a_plain_receipt_stays_calm_whatever_stale_discount_the_reply_carries(dtext, ptext):
    d = run(PLAIN, discount_text=dtext, paid_text=ptext)
    assert total(d) == (90.0, "ok") and codes(d) == [] and "total" not in d["reasons"]


@pytest.mark.parametrize("line", ["Cena celkom 90.00 EUR", "Spolu: 90,00 EUR", "VISA 90.00"])
def test_the_owners_real_failure_stays_fixed_the_total_as_discount(line):
    page = f"Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 90.00 EUR\n{line}\nDPH 23%  Základ 73.17  DPH 16.83\nIČ DPH SK2020123456\n"
    d = run(page, discount_text="90.00", paid_text="90.00")
    assert total(d) == (90.0, "ok") and codes(d) == []


def test_a_paid_amount_larger_than_the_fuel_line_keeps_the_fuel_line_calm():
    page = "Dátum: 03.12.2026\nDiesel 15,00 l 2,000 30,00 EUR\nTovar 70,00 EUR\nZľava -35,00\nCena celkom 65,00 EUR\nIČ DPH SK2020123456\n"
    d = R.interpret_receipt(dict(BASE, quantity_text="15,00", unit_price_text="2,000", total_text="30,00", paid_text="65,00"), page, TODAY)
    assert total(d) == (30.0, "ok") and codes(d) == []


def test_settle_paid_boundary_in_cents():
    assert R.settle_paid(90.0, 90.0) is None and R.settle_paid(90.0, 100.0) is None and R.settle_paid(90.0, None) is None
    assert R.settle_paid(90.0, 89.99) is None                               # rounding tolerance of the printed cents (0.02), as in 0.9.2
    assert R.settle_paid(90.0, 89.97)["total"] == 89.97
    assert R.settle_paid(90.0, 90.01) is None and R.settle_paid(90.0, 0.0) is None and R.settle_paid(90.0, -5.0) is None
    assert R.settle_paid(2e9, 5.0)["total"] == 5.0 and R.settle_paid(90.0, float("nan")) is None
