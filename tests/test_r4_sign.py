"""0.9.0 round 4, A: ONE sign function over one normalised page text (invented strings only)."""
import pytest

from app import receipts as R

NEG_LINES = [
    "**Spolu:** **-45,11** EUR", "Spolu *-45,11* EUR", "|Spolu|-45,11|EUR|", "<td>-45,11</td> EUR", "Spolu<br>-45,11 EUR",
    "Spolu EUR/-45,11", "Spolu,-45,11 EUR", "Spolu;-45,11 EUR", 'Spolu "-45,11" EUR', "Spolu [-45,11] EUR", "Spolu --45,11 EUR",
    "Spolu Euro-45,11", "Spolu EURO-45,11", "Spolu ${-45,11}$ EUR", "Spolu: **-45,11**", "| Spolu | **-45,11** | EUR |", "Spolu _-45,11_ EUR",
    "Spolu -€45,11", "Spolu €-45,11", "Spolu -EUR 45,11", "Spolu EUR-45,11", "Spolu EUR -45,11",
    # other dash glyphs
    "Spolu —45,11 EUR", "Spolu ‒45,11 EUR", "Spolu ―45,11 EUR", "Spolu ‐45,11 EUR", "Spolu ‑45,11 EUR",
    "Spolu －45,11 EUR", "Spolu ﹣45,11 EUR", "Spolu ﹘45,11 EUR", "Spolu –45,11 EUR", "Spolu −45,11 EUR",
    # trailing
    "Spolu 45,11-", "Spolu 45,11 -", "Spolu 45,11 EUR-", "Spolu 45,11 EUR -", "Spolu 45,11 €-", "Spolu 45,11 € -", "Spolu 45,11 −",
    "Spolu 45,11 − EUR", "Spolu 45,11 - EUR", "Spolu 45,11-EUR",
    # spaced
    "Spolu: - 45,11", "Spolu = - 45,11", "Spolu EUR - 45,11", "Spolu − 45,11 EUR", "Spolu − 45,11 EUR", "− 45,11",
    # brackets
    "(45,11)", "( 45,11 )", "(EUR 45,11)", "Summe EUR (45,11)", "Summe: (45,11)", "Summe: ( 45,11 )", "Summe: (EUR 45,11)", "Betrag:\n(45,11)",
    "Summe: (45,11 EUR)",
    # whitespace and line breaks inside the line
    "Spolu -45,11\r\nEUR", "Spolu -45,11\rEUR", "Spolu -45,11 EUR", "Spolu -45,11　EUR", "Spolu -45,11 EUR", "Spolu -45,11\x0bEUR",
    "Spolu -45,11 \r\n EUR", "Spolu -45,11 EUR", "Spolu -45,11\x0cEUR", "Spolu -45,11\x85EUR", "Spolu -45,11 EUR", "Spolu -45,11 EUR",
    "Spolu -45,11 EUR", "Spolu -45,11 EUR", "Spolu -45,11\tEUR",
]


@pytest.mark.parametrize("line", NEG_LINES)
def test_every_negative_layout_is_a_sign(line):
    page = "STORNO\n05.03.2026\nDiesel 27,19 l\nCena 1,659 EUR/l\n" + line
    assert R.ocr_sign("45,11", page) == "negative"
    d = R.interpret_receipt(dict(BASE, total_text="45,11"), page, TODAY)
    assert d["fields"]["total_price_eur"] is None and d["marks"]["total"] == "check"
    assert "negative_amount" in [w["code"] for w in d["warnings"]]


@pytest.mark.parametrize("printed,line", [
    ("1 117,00", "Celkem Kč-1 117,00"), ("1 117,00", "Celkem 1 117,00 Kč-"), ("1 117,00", "Celkem -Kč 1 117,00"),
    ("17 500", "Celkem Ft-17 500"), ("17 500", "Celkem -Ft 17 500"), ("190,33", "Razem zł-190,33"), ("190,33", "Total lei-190,33"),
    ("1 117,00", "Celkem Kč -1 117,00"),
])
def test_a_minus_glued_to_any_currency_word_is_a_sign(printed, line):
    assert R.ocr_sign(printed, "Datum 05.03.2026\n" + line) == "negative"


POS_PAGES = [
    "Spolu 45,11 EUR\n--------\nKarta", "|:--|:--|\n|Spolu|45,11|", "|---|---|\n|Spolu|45,11|", "- Diesel 41,23 l\nSpolu 45,11 EUR",
    "Spolu 45,11 EUR\n-\n--\n---", "Diesel-45,11", "05.03.2026-45,11", "Cena - 45,11", "Diesel - 45,11 l", "41,23 l (45,11 EUR/l)",
    "- 45,11 l", "Summe (45,11)", "Rabatt -2,00\nSpolu 45,11 EUR", "Spolu 45,11 (inkl. MwSt)", "Spolu 45,11 - Tankstelle",
    "Spolu 45,11 l - 1,683 EUR/l", "Spolu 45,11-30,00", "Diesel -\n45,11 l", "−\nSpolu 45,11", "Text:\n-\n45,11", "Menge 45,11 l", "x 45,11\n- 12,00",
]


@pytest.mark.parametrize("page", POS_PAGES)
def test_dashes_that_are_not_a_sign_stay_positive(page):
    assert R.ocr_sign("45,11", page) == "positive"


def test_absent_and_too_many_are_their_own_states():
    assert R.ocr_sign("45,11", "nothing here") == "absent"
    assert R.ocr_sign("45,11", "Spolu 45,111") == "absent"
    assert R.ocr_sign("1", "x " + "1 " * 60) == "many"
    assert R.ocr_sign("1", "x " + "1 " * 50) == "positive"


def test_a_sign_far_away_does_not_count():
    assert R.ocr_sign("45,11", "-" + " " * 60 + "45,11") == "positive"


def test_the_window_is_bounded():
    page = "05.03.2026 " + "1 " * 9990
    import time
    start = time.perf_counter()
    R.ocr_sign("1", page)
    assert time.perf_counter() - start < 0.5


def test_norm_page_keeps_line_breaks_and_one_space():
    assert R.norm_page("a\r\nb\rc\x0bd\x0ce\x85f g h") == "a\nb\nc\nd\ne\nf\ng\nh"
    assert R.norm_page("a 　  b") == "a b"
    assert R.norm_page("**x** _y_ |z| <br> <td>q</td> {a} $b$ \"c\"") == "x y z q a b c"


def test_model_string_dash_class_and_normalisation_are_shared():
    for glyph in "‐‑‒–—―−﹘﹣－":
        assert R.is_negative(f"{glyph}27,19") is True
    assert R.is_negative("27,19") is False and R.is_negative("Diesel-27,19") is False


def test_evidence_and_sign_share_one_normalisation():
    page = "Spolu -45,11\r\nEUR"
    assert R.evidence("45,11 EUR", page) is True
    assert R.ocr_sign("45,11", page) == "negative"


def test_evidence_true_but_no_sign_occurrence_fails_closed(monkeypatch):
    monkeypatch.setattr(R, "ocr_sign", lambda printed, page: "absent")
    d = R.interpret_receipt(dict(BASE), TEXT, TODAY)
    assert d["marks"]["total"] == "check" and "not_in_text" in [w["code"] for w in d["warnings"]]
    assert d["fields"]["total_price_eur"] is None


def test_more_than_fifty_occurrences_make_the_field_check(monkeypatch):
    page = "05.03.2026 27,19 l 1,659 EUR/l 45,11 EUR " + "7 " * 60
    d = R.interpret_receipt(dict(BASE, quantity_text="7", unit_price_text=None, total_text=None), page, TODAY)
    assert d["marks"]["liters"] == "check" and "number_ambiguous" in [w["code"] for w in d["warnings"]]
    assert d["fields"]["liters"] is None


def test_the_cap_of_40_receipts_is_checked_before_building_drafts():
    import inspect
    source = inspect.getsource(R._scan)
    assert source.index("MAX_RECEIPTS_PER_UPLOAD") < source.index("build_draft")


from datetime import date  # noqa: E402

TODAY = date(2026, 12, 15)
BASE = {"date_text": "05.03.2026", "quantity_text": "27,19", "quantity_unit": "l", "unit_price_text": "1,659",
        "total_text": "45,11", "currency": "EUR", "country_printed": None, "city": None, "fuel_type": "Diesel"}
TEXT = "Testovice 05.03.2026 27,19 l 1,659 45,11 EUR"
