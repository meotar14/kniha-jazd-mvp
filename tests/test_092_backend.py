"""0.9.2 backend: a plain receipt never talks about a discount. A discount the model names that is structurally impossible
(D <= 0 or D >= the fuel line, exact cents) is no discount at all. INVENTED receipts only."""
import pytest

from app import receipts as R
from test_r5 import BASE, TODAY, codes, total

PLAIN = ("Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 90.00 EUR\nCena celkom 90.00 EUR\nPlatba kartou 90.00 EUR\n"
         "DPH 23%  Základ 73.17  DPH 16.83\nIČ DPH SK2020123456\n")
PLAIN_MODEL = dict(BASE, quantity_text="50.000", unit_price_text="1.800", total_text="90.00")


VAT_PLAIN = PLAIN.replace("Platba kartou 90.00 EUR", "VISA 90.00")


def run(text, **kw):
    return R.interpret_receipt(dict(PLAIN_MODEL, **kw), text, TODAY)


@pytest.mark.parametrize("dtext,ptext", [("90.00", None), ("90.00", "90.00"), (None, "90.00"), ("0", None), ("0,00", None), ("-0,00", None), ("", None), ("100.00", "90.00")])
def test_a_plain_receipt_stays_calm_whatever_impossible_discount_the_model_names(dtext, ptext):
    d = run(PLAIN, discount_text=dtext, paid_text=ptext)
    assert total(d) == (90.0, "ok") and codes(d) == [] and "total" not in d["reasons"]


def test_the_total_as_discount_with_a_different_paid_amount_is_the_paid_rule_not_a_discount_story():
    d = run(PLAIN, discount_text="90.00", paid_text="73.17")
    assert total(d) == (73.17, "check") and codes(d) == ["discount_check"] and "nie je menšia" not in d["reasons"]["total"]


def test_settle_discount_is_none_for_d_not_below_the_fuel_line_and_exact_in_cents():
    assert R.settle_discount(90.0, 90.0, True, 90.0) is None
    assert R.settle_discount(90.0, 120.0, True, None) is None
    assert R.settle_discount(90.0, 89.99, True, None)["total"] == pytest.approx(0.01)                      # one cent below the line is still a possible discount
    assert R.settle_discount(90.0, 90.004, True, None) is None                              # same cents as the line


def test_a_real_discount_receipt_is_still_amber_exactly_as_in_091():
    page = "Dátum: 03.12.2026\nDiesel 40,00 l 2,000 80,00 EUR\nZľava -9,00\nCena celkom 71,00 EUR\nIČ DPH SK2020123456\n"
    d = R.interpret_receipt(dict(BASE, discount_text="-9,00", paid_text="71,00"), page, TODAY)
    assert total(d) == (71.0, "check") and codes(d) == ["discount_check"]
    assert "80,00" in d["reasons"]["total"] and "9,00" in d["reasons"]["total"] and "71,00" in d["reasons"]["total"]
    d = R.interpret_receipt(dict(BASE), page, TODAY)                                          # the model named nothing: the negative line decides, as before
    assert total(d)[1] == "check" and codes(d) == ["discount_check"]


def test_a_possible_discount_is_never_calm_even_when_it_looks_like_a_page_number():
    d = run(PLAIN, discount_text="16.83")
    assert total(d)[1] == "check" and codes(d) == ["discount_check"]                        # 0 < D < T stays amber (known limit)


# ---- round 2
BIG = ("Dátum: 03.12.2026\nDiesel 15,00 l 2,000 30,00 EUR\nTovar 70,00 EUR\nZľava -35,00\nCena celkom 65,00 EUR\nIČ DPH SK2020123456\n")


def run_big(page, **kw):
    return R.interpret_receipt(dict(BASE, quantity_text="15,00", unit_price_text="2,000", total_text="30,00", **kw), page, TODAY)


def test_a_total_without_cents_raises_nothing_and_stays_amber_when_a_discount_is_named():
    out = R.settle_discount(2e9, 5.0, True, None)
    assert out is not None and "reason" in out and out["total"] == pytest.approx(2e9 - 5.0)
    assert R.settle_discount(float("inf"), 5.0, True, None) is not None
    assert R.settle_discount(float("nan"), 5.0, True, None) is not None


def test_a_signed_discount_larger_than_the_fuel_line_stays_amber():
    d = run_big(BIG, discount_text="35,00", paid_text="65,00")
    assert total(d) == (30.0, "check") and codes(d) == ["discount_check"] and "nie je menšia" in d["reasons"]["total"]


def test_the_same_discount_printed_without_a_minus_is_no_discount_and_calm():
    d = run_big(BIG.replace("-35,00", "35,00"), discount_text="35,00", paid_text="65,00")
    assert total(d) == (30.0, "ok") and codes(d) == []


def test_exact_cents_boundary_of_the_guard():
    assert R.settle_discount(90.0, 89.996, True, None) is None            # 8999.6 -> 9000 cents: not smaller
    out = R.settle_discount(90.0, 89.994, True, None)                     # 8999 cents: still a discount
    assert out is not None and out["total"] == pytest.approx(0.006)


# ---- round 5: no paid == fuel line rule (it hid a real unsigned discount when the model read paid as the fuel line)
SUB = "Dátum: 03.12.2026\nDiesel 40.000 L 2.000 EUR/L 80.00 EUR\n{x}\nZľava 9.00 EUR\nNa úhradu 71.00 EUR\nVISA 71.00 EUR\nIČ DPH SK2020123456\n"


def run80(page, **kw):
    return R.interpret_receipt(dict(BASE, quantity_text="40.000", unit_price_text="2.000", total_text="80.00", **kw), page, TODAY)


@pytest.mark.parametrize("x", ["Medzisúčet 80.00 EUR", "23% 65.04 14.96 EUR 80.00 EUR"])
def test_r5_unsigned_discount_with_paid_read_as_the_fuel_line_is_amber_71_never_calm(x):
    d = run80(SUB.format(x=x), discount_text="9.00", paid_text="80.00")
    assert total(d) == (71.0, "check") and codes(d) == ["discount_check"] and "iná suma" in d["reasons"]["total"]


def test_r5_coincidence_discount_equal_to_a_shop_item_is_amber_net_75():
    page = "Dátum: 03.12.2026\nDiesel 40.000 L 2.000 EUR/L 80.00 EUR\nZľava 5.00 EUR\nKáva 5.00 EUR\nSpolu 80.00 EUR\nVISA 80.00\n"
    d = run80(page, discount_text="5.00", paid_text="80.00")
    assert total(d) == (75.0, "check") and codes(d) == ["discount_check"] and "iná suma" in d["reasons"]["total"]


@pytest.mark.parametrize("dtext", ["16.83", "73.17"])
def test_r5_known_limit_safe_direction_vat_amount_or_base_as_discount_is_amber(dtext):
    # known limit, safe direction: a smaller number the model names as discount cannot be refuted by numbers alone
    d = run(VAT_PLAIN, discount_text=dtext, paid_text="90.00")
    assert total(d)[1] == "check" and codes(d) == ["discount_check"] and total(d)[0] == pytest.approx(90.0 - float(dtext))


@pytest.mark.parametrize("line", ["Cena celkom 90.00 EUR", "Spolu: 90,00 EUR", "VISA 90.00", "Cena celkom 90,00 EUR"])
@pytest.mark.parametrize("ptext", ["90.00", None])
def test_r5_the_owners_real_failure_stays_fixed_the_total_as_discount(line, ptext):
    dtext = "90,00" if "," in line else "90.00"
    page = f"Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 90.00 EUR\n{line}\nDPH 23%  Základ 73.17  DPH 16.83\nIČ DPH SK2020123456\n"
    d = run(page, discount_text=dtext, paid_text=ptext)
    assert total(d) == (90.0, "ok") and codes(d) == []


def test_r5_exact_cents_signed_and_zero():
    assert R.settle_discount(90.0, 89.996, True, 90.0) is None
    assert R.settle_discount(90.0, 89.994, True, 90.0)["total"] == pytest.approx(0.006)
    out = R.settle_discount(90.0, 95.0, True, None, signed=True)                  # signed D >= T stays amber
    assert out["total"] == 90.0 and "nie je menšia" in out["reason"]
    assert R.settle_discount(90.0, 0.0, True, None) is None and R.settle_discount(90.0, 0.003, True, None) is None


def test_r5_unreadable_discount_with_paid_equal_total_is_amber():
    page = "Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 90.00 EUR\nVISA 90.00\nIČ DPH SK2020123456\n"
    d = run(page, discount_text="1.800", paid_text="90.00")
    assert total(d)[1] == "check" and "výšku sa nepodarilo prečítať" in d["reasons"]["total"]


def test_r5_signed_discount_with_paid_equal_total_takes_the_discount_path():
    page = "Dátum: 03.12.2026\nDiesel 40.000 L 2.000 80.00 EUR\nZľava -9.00\nSpolu 80.00 EUR\nIČ DPH SK2020123456\n"
    d = run80(page, discount_text="9.00", paid_text="80.00")
    assert total(d) == (71.0, "check") and "iná suma" in d["reasons"]["total"]
