"""0.9.3: the price is the PAID amount when it is smaller than the fuel line, else the fuel line. No discount is interpreted
(the model is not asked for one). INVENTED receipts only."""
import pytest

from app import receipts as R
from test_r5 import BASE, TODAY, codes, total

VAT_PAGE = ("Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 23% 90.00 EUR\nCena celkom: 90.00 EUR\n"
            "DPH  Základ  Daň  Obrat\n23% 73.17 16.83 EUR 90.00 EUR\nRekapitulácia\nSpolu: 73.17 16.83 EUR 90.00 EUR\nIČ DPH SK2020123456\n")
MODEL = dict(BASE, quantity_text="50.000", unit_price_text="1.800", total_text="90.00")
PAGE80 = "Dátum: 03.12.2026\nDiesel 40.000 L 2.000 EUR/L 80.00 EUR\n{x}Cena celkom 71.00 EUR\nVISA 71.00\nIČ DPH SK2020123456\n"
MODEL80 = dict(BASE, quantity_text="40.000", unit_price_text="2.000", total_text="80.00")


def run(page=VAT_PAGE, model=MODEL, **kw):
    return R.interpret_receipt(dict(model, **kw), page, TODAY)


def test_a_vat_amount_named_as_discount_does_not_touch_a_plain_receipt():
    d = run(discount_text="16.83", paid_text="90.00")
    assert total(d) == (90.0, "ok") and codes(d) == [] and "zľav" not in str(d["reasons"]).lower()


def test_b_stale_discount_key_is_ignored_even_when_garbage():
    for stale in ("16.83", "73.17", 5, ["x"], {"a": 1}):
        d = run(paid_text="90.00", discount_text=stale)
        assert total(d) == (90.0, "ok") and codes(d) == []


def test_c_plain_receipt_calm():
    assert total(run(paid_text="90.00")) == (90.0, "ok") and codes(run(paid_text="90.00")) == []


def test_d_real_discount_paid_smaller_is_amber_with_reason():
    d = run(PAGE80.format(x="Zľava -9.00\n"), MODEL80, paid_text="71.00")
    assert total(d) == (71.0, "check") and codes(d) == ["discount_check"]
    assert d["reasons"]["total"] == "Zaplatená suma (71,00) je nižšia než cena riadku paliva (80,00)."


def test_e_paid_not_read_negative_line_backstop_amber():
    d = run(PAGE80.format(x="Zľava -9.00\n"), MODEL80, paid_text=None)
    assert total(d) == (71.0, "check") and codes(d) == ["discount_check"] and "záporná suma" in d["reasons"]["total"]


def test_f_paid_not_read_no_negative_line_stays_fuel_line_calm():
    d = run(PAGE80.format(x="Zľava 9.00\n"), MODEL80, paid_text=None)
    assert total(d) == (80.0, "ok") and codes(d) == []


def test_g_basket_paid_larger_keeps_fuel_line():
    page = "Dátum: 03.12.2026\nDiesel 40.000 L 2.000 EUR/L 80.00 EUR\nKáva 2.50 EUR\nCena celkom 82.50 EUR\nIČ DPH SK2020123456\n"
    d = run(page, MODEL80, paid_text="82.50")
    assert total(d) == (80.0, "ok") and codes(d) == []


def test_h_paid_misread_smaller_is_amber_with_that_amount():
    d = run(paid_text="73.17")
    assert total(d) == (73.17, "check") and codes(d) == ["discount_check"]


@pytest.mark.parametrize("ptext", ["-71.00", "55.55"])
def test_i_paid_negative_or_not_on_page_is_ignored(ptext):
    page = PAGE80.format(x="Zľava 9.00\nPreplatok -71.00\n")
    d = run(page, MODEL80, paid_text=ptext)
    assert total(d)[0] == 80.0 or "záporná suma" in d["reasons"]["total"]
    assert "Zaplatená suma" not in str(d["reasons"].get("total"))


def test_warning_and_reasons_never_talk_about_a_discount():
    d = run(PAGE80.format(x=""), MODEL80, paid_text="71.00")
    assert total(d) == (71.0, "check")
    texts = [w["text"] for w in d["warnings"]]
    assert texts == ["Zaplatená suma sa líši od ceny riadku paliva, skontroluj ju."]
    assert not any("zľav" in t.lower() for t in texts + list(d["reasons"].values()))
    d = run(PAGE80.format(x="Zľava -9.00\n"), MODEL80, paid_text=None)          # the backstop path too
    assert not any("zľav" in t.lower() for t in [w["text"] for w in d["warnings"]] + list(d["reasons"].values()))


def test_a_lone_rounding_line_up_to_the_cent_tolerance_stays_calm():
    page = "Dátum: 03.12.2026\nDiesel 40.000 L 2.000 EUR/L 80.00 EUR\nZaokrúhlenie -0.01\nCena celkom 80.00 EUR\nIČ DPH SK2020123456\n"
    d = run(page, MODEL80, paid_text="80.00")
    assert total(d) == (80.0, "ok") and codes(d) == []
    d = run(page.replace("-0.01", "-0.02"), MODEL80, paid_text="80.00")
    assert total(d) == (80.0, "ok") and codes(d) == []
    d = run(page.replace("-0.01", "-0.03"), MODEL80, paid_text="80.00")
    assert total(d)[1] == "check" and codes(d) == ["discount_check"]
