"""0.9.0 round 4, D and E: numbers are compared by their numeric token as a whole number; unit checked on the page."""
from datetime import date

import pytest

from app import receipts as R

TODAY = date(2026, 12, 15)
BASE = {"date_text": "03.12.2026", "quantity_text": "41,23", "quantity_unit": "l", "unit_price_text": "1,683",
        "total_text": "69,39", "currency": "EUR", "country_printed": "SK", "city": None, "fuel_type": "Diesel"}


def run(page, **kw):
    return R.interpret_receipt(dict(BASE, **kw), page, TODAY)


def all_ok(d):
    return d["warnings"] == [] and all(m == "ok" for m in d["marks"].values())


# ---- D evidence on the numeric token only
@pytest.mark.parametrize("page,kw", [
    ("Dátum: 03.12.2026\nDiesel 41,23 L 1,683 69,39 EUR\nIČ DPH SK2020999111\nEUR", {"quantity_text": "41,23 l"}),
    ("Dátum: 03.12.2026\n| Diesel | 41,23 | l | 1,683 | 69,39 | EUR |\nIČ DPH SK2020999111", {}),
    ("Dátum: 03.12.2026\nDiesel 41,23l 1,683 69,39 EUR\nIČ DPH SK2020999111", {"quantity_text": "41,23 l"}),
    ("Dátum: 03.12.2026\nDiesel 41,23 l 1,683 **69,39** EUR\nIČ DPH SK2020999111", {"total_text": "69,39 EUR"}),
    ("Dátum: 03.12.2026\nDiesel 41,23 l 1,683 69,39 €\nIČ DPH SK2020999111", {"total_text": "69,39 EUR"}),
    ("Dátum: 03.12.2026\nDiesel 41,23 l 1,683 €/l 69,39 EUR\nIČ DPH SK2020999111", {"unit_price_text": "1,683 EUR/l"}),
    ("Dátum: 03.12.2026\nDiesel 41, 23 l 1,683 69,39 EUR\nIČ DPH SK2020999111", {}),
    ("Dátum: 03.12.2026\nDiesel 41,23 l 1,683 69,39 EUR\nIČ DPH SK2020999111", {"quantity_text": "41,23 L", "total_text": "69,39 €"}),
])
def test_unit_and_currency_suffixes_do_not_decide_the_evidence(page, kw):
    assert all_ok(run(page, **kw))


def test_one_dropped_number_does_not_turn_the_others_into_not_in_text():
    d = run("Dátum: 03.12.2026\nDiesel 41,23 l 1,683 69,39 EUR\nIČ DPH SK2020999111", total_text="70,39")
    assert [w["code"] for w in d["warnings"]] == ["not_in_text", "arithmetic_not_computable"]
    assert d["reasons"]["liters"] == "Výpočet litre × cena sa nedal skontrolovať."


@pytest.mark.parametrize("printed,page", [("41", "x 41,02 l"), ("1", "x 1,683"), ("659", "x 1.659"), ("234,56", "x 1.234,56"), ("234,56", "x 1,234.56"),
                                            ("23", "x 41,23"), ("41,2", "x 41,23"), ("1,68", "x 1,683"), ("141,23", "x 41,23"), ("69", "x 69,10"),
                                            ("92", "x 91,92"), ("5", "x 1'5")])
def test_a_fragment_of_a_longer_number_is_not_evidence(printed, page):
    assert R.evidence(printed, page, "number") is False


@pytest.mark.parametrize("printed,page", [("41,23", "x 41,23 l"), ("41,23", "41,23"), ("1 117,00", "Celkem 1 117,00 Kč"), ("41", "Diesel 41 l"),
                                            ("45,11", "Spolu: **45,11**"), ("45,11", "| 45,11 |"), ("69,39", "69,39."), ("1,683", "(1,683 EUR/l)"),
                                            ("41,23", "41, 23 l"), ("27,19", "a\n27,19\nb")])
def test_a_whole_number_token_is_evidence(printed, page):
    assert R.evidence(printed, page, "number") is True


def test_a_fragment_is_dropped_in_the_draft():
    d = run("Dátum: 03.12.2026\nDiesel 41,02 l 1,683 EUR/l 69,04 EUR\nIČ DPH SK2020999111", quantity_text="41", total_text="69,04")
    assert d["fields"]["liters"] is None and d["marks"]["liters"] == "check" and "not_in_text" in [w["code"] for w in d["warnings"]]
    d = run("Dátum: 03.12.2026\nDiesel 41,06 l 1,683 EUR/l 69,10 EUR\nIČ DPH SK2020999111", quantity_text="41,06", total_text="69")
    assert d["fields"]["total_price_eur"] is None and "not_in_text" in [w["code"] for w in d["warnings"]]


# ---- D unreadable model strings
@pytest.mark.parametrize("text", ["69,l0", "41,O6", "41,\n06", "4I,23", "4.1e1", "S9,40", "1O,50", "27,19\n1,659", "17O,49", "2 x 3,00"])
def test_an_unreadable_model_number_is_check_unreadable(text):
    assert R.number_unreadable(text) is True


@pytest.mark.parametrize("text", ["41,23", "41,23 l", "1,683 EUR/l", "1 234,56", "EUR 45,11", "€45,11", "45,11 €", "12 m3", "12 m³", "Kč 1 117,00", "37", "69,39 EUR"])
def test_a_readable_model_number_is_not_flagged(text):
    assert R.number_unreadable(text) is False


def test_a_garbled_copy_of_the_ocr_is_check_unreadable_not_a_truncated_ok():
    page = "Dátum: 03.12.2026\nDiesel 41,06 l 1,683 EUR/l 69,l0 EUR\nIČ DPH SK2020999111"
    d = run(page, quantity_text="41,06", total_text="69,l0")
    assert d["fields"]["total_price_eur"] is None and d["marks"]["total"] == "check" and d["reasons"]["total"] == "Číslo sa nepodarilo prečítať."
    page = "Dátum: 03.12.2026\nDiesel 41,\n06 l 1,683 EUR/l 69,10 EUR\nIČ DPH SK2020999111"
    d = run(page, quantity_text="41,\n06", total_text="69,10")
    assert d["fields"]["liters"] is None and d["marks"]["liters"] == "check" and d["reasons"]["liters"] == "Číslo sa nepodarilo prečítať."


# ---- D tolerance (#32): widen, never tighten
@pytest.mark.parametrize("q,p,t", [("48,73", "1,60", "78,21"), ("48,73", "1,59", "77,30"), ("12,3", "1,659", "20,47"), ("5,0", "1,659", "8,32"),
                                    ("41,23", "1,683", "69,39"), ("20,0", "1,60", "32,05"), ("60,00", "1,65", "99,30")])
def test_an_honest_receipt_with_a_coarse_price_or_quantity_fits(q, p, t):
    assert R.resolve_numbers(q, p, t)["status"] == "fit"


@pytest.mark.parametrize("q,p,t", [("41,23", "1,683", "69,90"), ("48,73", "1,60", "79,00"), ("12,3", "1,659", "21,00"), ("41,23", "1,683", "72,00"),
                                    ("27,19", "1,659", "46,00")])
def test_a_real_mismatch_still_does_not_fit(q, p, t):
    assert R.resolve_numbers(q, p, t)["status"] == "nofit"


def test_the_tolerance_never_gets_narrower_than_before():
    for total in (1.0, 20.0, 69.39, 100.0, 500.0):
        assert R.tolerance_for(total, 3, 2, 2) >= max(0.05, 0.003 * total)
        assert R.tolerance_for(total, 0, 0, 0) >= max(0.05, 0.003 * total)


def test_the_widening_follows_the_printed_decimals():
    wide = R.tolerance_for(78.21, 2, 2, 2, q=48.73, p=1.60)
    narrow = R.tolerance_for(78.21, 2, 3, 2, q=48.73, p=1.60)
    assert wide > narrow


# ---- E unit
@pytest.mark.parametrize("page,kw,code", [
    ("05.03.2026\nLadestrom 35,20 kWh\nPreis 0,550 EUR/kWh\nBetrag 19,36 EUR\nEUR", dict(quantity_text="35,20", unit_price_text="0,550", total_text="19,36", quantity_unit=None), "unit_kWh"),
    ("05.03.2026\nLadestrom 35,20 kWh\nPreis 0,550 EUR/kWh\nBetrag 19,36 EUR\nEUR", dict(quantity_text="35,20", unit_price_text="0,550", total_text="19,36", quantity_unit="l"), "unit_kWh"),
    ("05.03.2026\nCNG 14,80 kg\nCena 1,299 EUR/kg\nSpolu 19,23 EUR", dict(quantity_text="14,80", unit_price_text="1,299", total_text="19,23", quantity_unit=None), "unit_kg"),
    ("01.12.2026\nLPG 22,40 kg x 0,899 20,14\nSpolu 20,14 EUR", dict(date_text="01.12.2026", quantity_text="22,40 kg", unit_price_text="0,899", total_text="20,14", quantity_unit=None), "unit_kg"),
    ("11.12.2026\nProgram Premium 2 ks x 3,00 6,00\nSpolu 6,00 EUR", dict(date_text="11.12.2026", quantity_text="2", unit_price_text="3,00", total_text="6,00", quantity_unit=None), "unit_other"),
    ("05.03.2026\nWash 3 stk 2,00 6,00\nSpolu 6,00 EUR", dict(quantity_text="3", unit_price_text="2,00", total_text="6,00", quantity_unit="l"), "unit_other"),
    ("05.03.2026\nPlyn 12,00 m3 1,100 13,20\nSpolu 13,20 EUR", dict(quantity_text="12,00", unit_price_text="1,100", total_text="13,20", quantity_unit=None), "unit_other"),
    ("05.03.2026\nFlaschen 6 pcs 1,00 6,00\nSpolu 6,00 EUR", dict(quantity_text="6", unit_price_text="1,00", total_text="6,00", quantity_unit=None), "unit_other"),
])
def test_a_non_litre_unit_on_the_quantity_line_is_forced(page, kw, code):
    d = run(page, **dict(dict(date_text="05.03.2026", country_printed=None), **kw))
    assert d["fields"]["liters"] is None and d["marks"]["liters"] == "missing"
    assert [w["code"] for w in d["warnings"]] == [code]


@pytest.mark.parametrize("page,kw,liters", [
    ("05.03.2026\nAutoumyvaren\nUmytie 1 x 4,50\nSpolu 4,50 EUR", dict(quantity_text="1", unit_price_text="4,50", total_text="4,50", quantity_unit=None), 1.0),
    ("05.03.2026\nProdukt 5 4,00 20,00\nSpolu 20,00 EUR", dict(quantity_text="5", unit_price_text="4,00", total_text="20,00", quantity_unit="l"), 5.0),
    ("05.03.2026 Diesel\t85,14\t2,040\t173,69\tEUR", dict(quantity_text="85,14", unit_price_text="2,040", total_text="173,69"), 85.14),
])
def test_no_litre_token_on_the_page_keeps_the_litres_amber(page, kw, liters):
    """Round 4b: an honest receipt that prints no unit keeps its litres, only the litres mark is amber."""
    d = run(page, **dict(dict(date_text="05.03.2026", country_printed=None), **kw))
    assert d["fields"]["liters"] == liters and d["marks"]["liters"] == "check" and d["reasons"]["liters"] == "Na bločku nie je vidieť jednotku litre."
    assert [w["code"] for w in d["warnings"]] == ["unit_not_printed"]
    assert d["warnings"][0]["text"] == "Na bločku nie je vidieť jednotku litre, skontroluj množstvo."
    assert d["marks"]["unit_price"] == "ok" and d["marks"]["total"] == "ok" and d["marks"]["date"] == "ok"


def test_unit_not_printed_adds_no_second_reason_when_the_arithmetic_does_not_fit():
    d = run("05.03.2026\nProdukt 5 4,00 25,00\nSpolu 25,00 EUR", date_text="05.03.2026", country_printed=None,
            quantity_text="5", unit_price_text="4,00", total_text="25,00", quantity_unit=None)
    assert d["reasons"]["liters"] == "Litre × cena sa nerovnajú sume." and [w["code"] for w in d["warnings"]] == ["arithmetic_mismatch"]


def test_a_printed_kwh_or_kg_page_is_still_blank():
    d = run("05.03.2026\nLadestrom 35,20 kWh\nPreis 0,550 EUR/kWh\nBetrag 19,36 EUR", date_text="05.03.2026", country_printed=None,
            quantity_text="35,20", unit_price_text="0,550", total_text="19,36", quantity_unit=None)
    assert d["fields"]["liters"] is None and [w["code"] for w in d["warnings"]] == ["unit_kWh"]


@pytest.mark.parametrize("litre_text", ["41,23 l", "41,23l", "41,23 L", "41,23 Lt", "41,23 ltr", "41,23 Liter", "41,23 litre", "41,23 litri", "41,23 litrov", "| 41,23 | l |"])
def test_a_litre_token_keeps_the_litres(litre_text):
    d = run(f"Dátum: 03.12.2026\nDiesel {litre_text} 1,683 69,39 EUR\nIČ DPH SK2020999111", quantity_text="41,23")
    assert all_ok(d)


def test_a_bag_line_on_another_line_does_not_force_a_unit():
    d = run("Dátum: 03.12.2026\nDiesel 41,23 l 1,683 69,39 EUR\nTaška 1 ks 0,20\nIČ DPH SK2020999111")
    assert d["marks"]["liters"] == "ok" and not {"unit_other", "unit_not_printed"} & {w["code"] for w in d["warnings"]}


@pytest.mark.parametrize("printed,page,expected", [("41", "x 41,02 l", False), ("1", "x 1,683", False), ("659", "x 1.659", False), ("234,56", "x 1.234,56", False),
                                                     ("41,23", "x 41,23 l", True), ("41", "Diesel 41 l", True)])
def test_a_bare_number_without_a_kind_is_also_a_whole_number(printed, page, expected):
    assert R.evidence(printed, page) is expected
