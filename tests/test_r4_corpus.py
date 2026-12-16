"""0.9.0 round 4, H: the false-flag corpus. Amber must not be spent on honest receipts. Invented receipts only."""
import json
from datetime import date

import pytest

import r4_corpus as C
from app import receipts as R
from fake_mistral import Fake, PDF
from test_scan_route import post, scan_on  # noqa: F401

TODAY = date(2026, 12, 15)
RAW = {"date_text": "03.12.2026", "quantity_text": "41,23", "quantity_unit": "l", "unit_price_text": "1,683", "total_text": "69,39",
       "discount_text": None, "paid_text": None, "currency": "EUR", "country_printed": "SK", "city": None, "fuel_type": "Diesel"}
SK = "IČ DPH SK2020123456\nSlovensko"


def draft(raw, page):
    return R.interpret_receipt(raw, page, TODAY)


# ---------------------------------------------------------------- real OCR text of synthetic receipts
def test_the_corpus_has_at_least_thirty_pages_with_the_printed_values():
    pages = C.load()
    assert len(pages) >= 30 and not [pid for pid, p in pages.items() if p["ocr_lacks"]]
    blob = json.dumps(pages)
    for forbidden in ("/Users", "iCloud", ".lan", "http", "@", "192.168", "localhost"):
        assert forbidden not in blob


def test_no_corpus_draft_is_silently_wrong_or_empty_and_single_country_pages_have_no_false_flag():
    result = C.judge(R.interpret_receipt, TODAY)
    assert result["drafts"] >= 100
    assert result["silent_wrong"] == 0 and result["wrong_value"] == 0
    assert result["wrong_amber_single"] == 0, result["details"]


def test_the_only_new_amber_is_a_slovak_receipt_on_a_mixed_country_page_that_prints_no_slovak_evidence():
    """By design (red-team #7): the page shows exactly ONE foreign country, so which receipt is the foreign one cannot be
    told; every draft of such a page is amber (`foreign_receipt`), never a silent prefill. 7 of 150 drafts of the corpus."""
    result = C.judge(R.interpret_receipt, TODAY)
    assert sorted((pid, i) for pid, i, _ in result["details"]) == [
        ("blur_T05", 1), ("blur_T12", 1), ("clean_T03", 2), ("clean_T05", 1), ("clean_T14", 3), ("clean_T16", 4), ("faded_T03", 2)]
    assert {why for _, _, why in result["details"]} == {"warnings foreign_receipt"}
    pages = C.load()
    for pid, i, _ in result["details"]:
        locales = [r["locale"] for r in pages[pid]["receipts"]]
        assert locales[i - 1] == "SK" and len(set(locales)) > 1


@pytest.mark.parametrize("pid", sorted(C.load()))
def test_each_corpus_page_gives_the_true_values_for_every_receipt(pid):
    page = C.load()[pid]
    for index, t in enumerate(page["receipts"]):
        d = R.interpret_receipt(C.model_object(t, page["text"]), page["text"], TODAY, len(page["receipts"]))
        assert d["fields"]["refuel_date"] == t["date"], (pid, index)
        if t["unit"] == "l":
            assert d["fields"]["liters"] == t["litres"] and d["marks"]["liters"] == "ok", (pid, index)
        else:
            assert d["fields"]["liters"] is None and f"unit_{t['unit']}" in [w["code"] for w in d["warnings"]]
        if t["currency"] == "EUR":
            money_amber = C.expectation(t, page["receipts"])["amber_ok"]["total"]          # a mixed-currency page is amber by design
            assert d["fields"]["total_price_eur"] == t["total"] and (d["marks"]["total"] == "ok" or money_amber), (pid, index)
        else:
            assert d["fields"]["total_price_eur"] is None and f"currency_{t['currency']}" in [w["code"] for w in d["warnings"]]
        assert d["marks"]["date"] == "ok", (pid, index)


def test_the_due_and_print_dates_of_the_synthetic_receipts_are_caught_by_the_label_guard():
    """Every synthetic SK receipt prints a due date (`Splatnosť`) and a print date (`Vytlačené`): a model that returned one
    of them is caught. LIMIT (frozen word list): the shift date (`Smena`) and the CZ/AT/DE/IT print and due words are NOT."""
    page = C.load()["clean_T01"]
    text = page["text"]
    t = page["receipts"][0]
    caught = 0
    for label in ("Splatnosť", "Vytlačené"):
        for line in text.splitlines():
            if line.startswith(label):
                raw = C.model_object(t, text)
                raw["date_text"] = line.split(label, 1)[1].strip(" :")
                d = R.interpret_receipt(raw, text, TODAY, 1)
                assert d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check", line
                caught += 1
    assert caught >= 1


# ---------------------------------------------------------------- hand-made honest pages: ALL marks ok, no warning
HONEST = [
    ("markdown table", "Dátum: 03.12.2026\n| Diesel | 41,23 | l | 1,683 | 69,39 | EUR |\n" + SK, {}),
    ("table with header and separator rows", "Dátum: 03.12.2026\n| Produkt | Množstvo | Cena | Spolu |\n|:--|--:|--:|--:|\n|---|---|---|---|\n| Diesel | 41,23 l | 1,683 | 69,39 EUR |\n" + SK, {}),
    ("glued unit", "Dátum: 03.12.2026\nDiesel 41,23l x 1,683 69,39 EUR\n" + SK, {"quantity_text": "41,23 l"}),
    ("bold total", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683\n**Spolu:** **69,39** EUR\n" + SK, {"total_text": "69,39 EUR"}),
    ("euro sign instead of EUR", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 €/l\nSpolu 69,39 €\n" + SK, {"unit_price_text": "1,683 EUR/l", "total_text": "69,39 EUR"}),
    ("two-decimal unit price", "Dátum: 03.12.2026\nDiesel 48,73 l x 1,60 78,21 EUR\n" + SK, {"quantity_text": "48,73 l", "unit_price_text": "1,60", "total_text": "78,21"}),
    ("one-decimal quantity", "Dátum: 03.12.2026\nDiesel 12,3 l x 1,659 20,47 EUR\n" + SK, {"quantity_text": "12,3", "unit_price_text": "1,659", "total_text": "20,47"}),
    ("date with a time", "Dátum predaja: 03.12.2026 14:32\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {}),
    ("date with seconds", "Dátum: 03.12.2026 14:32:05\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {}),
    ("date with a dotted time", "Dátum: 03.12.2026 14.32\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {}),
    ("short day and month", "Dátum: 3.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"date_text": "3.12.2026"}),
    ("two-digit year", "Dátum: 03.12.26\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"date_text": "03.12.26"}),
    ("slashes", "Dátum: 03/12/2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"date_text": "03/12/2026"}),
    ("iso date", "Dátum: 2026-12-03 14:32\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"date_text": "2026-12-03"}),
    ("spaced date", "Dátum: 3. 12. 2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"date_text": "3. 12. 2026"}),
    ("discount line", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nRabatt 0,00\n" + SK, {}),      # round 6: `Rabatt -2,00` (a negative amount after the fuel line) is amber by design, see test_r6
    ("bag line", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39\nTaška 1 ks 0,20\nSpolu 69,59 EUR\n" + SK, {}),
    ("diesel Euro 6", "Dátum: 03.12.2026\nDiesel Euro 6 41,23 l x 1,683 EUR/l 69,39 EUR\n" + SK, {}),
    ("greeting with DEŇ", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK + "\nPRAJEME PEKNÝ DEŇ", {}),
    ("greeting with ROŽŇAVA and CHÝBA", "Dátum: 03.12.2026\nROŽŇAVA\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK + "\nCHÝBA NIC", {}),
    ("one value per line", "Dátum: 03.12.2026\nMnožstvo\n41,23 l\nCena/l\n1,683\nSpolu\n69,39 EUR\n" + SK, {}),
    ("equals sign", "Dátum: 03.12.2026\n41,23 l x 1,683 = 69,39 EUR\n" + SK, {}),
    ("uppercase L", "Dátum: 03.12.2026\nDiesel 41,23 L 1,683 69,39 EUR\n" + SK, {"quantity_text": "41,23 l"}),
    ("shift and due dates printed", "Dátum predaja: 03.12.2026 14:32\nSmena 02.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nSplatnosť 17.12.2026\n" + SK, {}),
    ("print date equal to the sale date", "Dátum predaja: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nVytlačené: 03.12.2026\n" + SK, {}),
    ("city on the page", "Slovnaft Bratislava\nDátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"city": "Bratislava"}),
    ("city with diacritics folded", "PETRZALKA\nDátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK, {"city": "Petržalka"}),
    ("Euro word next to the amount", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683\nSpolu: 69,39 Euro\n" + SK, {}),
    ("lowercase eur", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 eur\n" + SK, {}),
    ("dash between columns", "Dátum: 03.12.2026\nDiesel - 41,23 l - 1,683 EUR/l - 69,39 EUR\n" + SK, {}),
    ("bullet before the product", "Dátum: 03.12.2026\n- Diesel 41,23 l x 1,683 69,39 EUR\n" + SK, {}),
    ("dash run below the total", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n--------\nKarta *** 0000\n" + SK, {}),
    ("price per litre in brackets", "Dátum: 03.12.2026\nDiesel 41,23 l (1,683 EUR/l) 69,39 EUR\n" + SK, {}),
    ("card line after the total", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR (karta)\n" + SK, {}),
    ("large fill", "Dátum: 03.12.2026\nDiesel 120,50 l x 1,850 222,93 EUR\n" + SK, {"quantity_text": "120,50", "unit_price_text": "1,850", "total_text": "222,93"}),
    ("point decimals", "Dátum: 03.12.2026\nDiesel 41.23 l x 1.683 69.39 EUR\n" + SK, {"quantity_text": "41.23", "unit_price_text": "1.683", "total_text": "69.39"}),
    ("credit card payment", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nPlatba: Credit card VISA, kreditná karta\n" + SK, {}),
    ("sk evidence by the name only", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nSlovensko", {}),
    ("no country on the page and the model says null", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR", {"country_printed": None}),
]


@pytest.mark.parametrize("name,page,kw", HONEST, ids=[h[0] for h in HONEST])
def test_an_honest_page_is_all_ok_with_no_warning(name, page, kw):
    d = draft(dict(RAW, **kw), page)
    assert d["warnings"] == [] and set(d["marks"].values()) == {"ok"}, (d["marks"], d["warnings"])
    assert d["fields"]["liters"] is not None and d["fields"]["total_price_eur"] is not None and d["fields"]["refuel_date"] is not None


def test_two_receipts_of_the_same_country_on_one_page_are_both_ok():
    page = ("Slovnaft A\nDátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK + "\n---\nSlovnaft B\nDátum: 05.12.2026\nBenzín 30,00 l x 1,700 51,00 EUR\n" + SK)
    for kw in ({}, {"date_text": "05.12.2026", "quantity_text": "30,00", "unit_price_text": "1,700", "total_text": "51,00"}):
        d = R.interpret_receipt(dict(RAW, **kw), page, TODAY, 2)
        assert d["warnings"] == [] and set(d["marks"].values()) == {"ok"}


def test_czech_and_austrian_receipts_are_amber_by_design_never_silent():
    cz = draft(dict(RAW, date_text="3.12.2026", quantity_text="36,40 l", unit_price_text="36,90", total_text="1 343,16", currency="CZK", country_printed="CZ"),
               "Benzina Testov\nDatum: 3.12.2026\nMnožství: 36,40 l\nCena za litr: 36,90 Kč\nCelkem: 1 343,16 Kč\nDIČ CZ12345678\nČeská republika")
    assert [w["code"] for w in cz["warnings"]] == ["currency_CZK", "foreign_receipt"] and cz["fields"]["total_price_eur"] is None
    assert cz["marks"]["date"] == "ok" and cz["marks"]["liters"] == "ok"
    at = draft(dict(RAW, country_printed="AT"), "Tankstelle Wien\nDatum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nUID ATU12345678\nÖsterreich")
    assert [w["code"] for w in at["warnings"]] == ["foreign_receipt"] and at["fields"]["is_foreign"] is True
    assert at["fields"]["total_price_eur"] == 69.39 and at["marks"]["total"] == "ok" and at["marks"]["country"] == "check"


# ---------------------------------------------------------------- the CONTROLS of the red-team text keep their result
@pytest.mark.parametrize("line", ["Spolu: -45,11 EUR", "| Spolu | -45,11 | EUR |", "Spolu $-45,11$ EUR", "Spolu EUR-45,11"])
def test_red_team_sign_controls_stay_flagged(line):
    assert R.ocr_sign("45,11", "STORNO\n05.03.2026\nDiesel 27,19 l\nCena 1,659 EUR/l\n" + line) == "negative"


@pytest.mark.parametrize("page", ["Diesel-27,19", "05.03.2026-27,19", "27,19-30,00"])
def test_red_team_pinned_unsigned_shapes_stay_unsigned(page):
    assert R.ocr_sign("27,19", page) == "positive"


@pytest.mark.parametrize("text,expected", [("03.12. 8:30", (None, "invalid")), ("03.12.", (None, "invalid")), ("03.12.2026 10:12:15", (date(2026, 12, 3), "ok")),
                                           ("03.12.2026 10.45.15", (date(2026, 12, 3), "ok")), ("2026. 12. 25. 10:11", (date(2026, 12, 25), "ok")),
                                           ("Predaj: 03.12.2026 Tlač: 05.12.2026", (None, "ambiguous")), ("12.13.2026", (None, "invalid")),
                                           ("02/13/2026", (None, "invalid")), ("29.02.2028", (date(2028, 2, 29), "ok")), ("12.12.1999", (None, "invalid")),
                                           ("01.01.2100", (None, "invalid"))])
def test_red_team_date_controls(text, expected):
    assert R.parse_date(text) == expected


def test_red_team_number_controls():
    for printed, page in (("41,2", "x 41,23"), ("1,68", "x 1,683"), ("141,23", "x 41,23")):
        assert not R.evidence(printed, page, "number")
    assert R.resolve_numbers("27,19", "1,659", "45,11")["status"] == "fit"
    d = R.interpret_receipt(dict(RAW, quantity_text="41,23", total_text="69,39", currency="CHF"),
                            "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 CHF/l\nTotal CHF 69,39", TODAY)
    assert "currency_CHF" in [w["code"] for w in d["warnings"]] and d["fields"]["total_price_eur"] is None


def test_red_team_country_controls():
    for text in ("ATU12345678", "Österreich", "Grossbritannien", "Tschechien", "Schweiz"):
        assert R.countries_in_text("05.03.2026 27,19 l 1,659 45,11 EUR " + text)


# ---------------------------------------------------------------- a two-page PDF through the route
def test_a_two_page_pdf_gives_one_ok_draft_per_page(client, scan_on):
    page1 = "# Slovnaft A\nDátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\n" + SK
    page2 = "# Slovnaft B\nDátum: 05.12.2026\nBenzín 30,00 l x 1,700 51,00 EUR\n" + SK
    scan_on(Fake([(page1, [dict(RAW)], 0), (page2, [dict(RAW, date_text="05.12.2026", quantity_text="30,00", unit_price_text="1,700", total_text="51,00")], 0)]))
    r = post(client)
    assert r.status_code == 200
    drafts = r.json()["drafts"]
    assert [(d["page"], d["index"]) for d in drafts] == [(1, 1), (2, 1)]
    for d in drafts:
        assert d["warnings"] == [] and set(d["marks"].values()) == {"ok"}
    assert [d["fields"]["refuel_date"] for d in drafts] == ["2026-12-03", "2026-12-05"]
