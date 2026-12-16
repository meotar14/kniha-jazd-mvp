"""0.9.0 round 4e: no OCR text stays in memory after a scan (E1); pinned known limits (E2c). Invented strings only."""
import types

import pytest

from app import receipts as R
from test_r4c import FUEL, clean, codes, run

MARKER = "ZXQV-UNIQUE-MARKER-4e17"


def _holds_marker(obj, seen, depth=0):
    if id(obj) in seen or depth > 6:
        return False
    seen.add(id(obj))
    if isinstance(obj, str):
        return MARKER in obj
    if isinstance(obj, (bytes, bytearray)):
        return MARKER.encode() in bytes(obj)
    if isinstance(obj, dict):
        return any(_holds_marker(k, seen, depth + 1) or _holds_marker(v, seen, depth + 1) for k, v in list(obj.items()))
    if isinstance(obj, (list, tuple, set, frozenset)):
        return any(_holds_marker(v, seen, depth + 1) for v in list(obj))
    if isinstance(obj, types.FunctionType):
        cells = [c.cell_contents for c in (obj.__closure__ or ()) if c.cell_contents is not None]
        return any(_holds_marker(v, seen, depth + 1) for v in cells)
    if hasattr(obj, "cache_info"):                      # an lru_cache wrapper keyed by the page text
        return obj.cache_info().currsize > 0
    return False


def test_e1_nothing_of_the_page_text_stays_reachable_from_the_module_after_a_scan():
    page = f"Dátum 03.12.2026 {MARKER}\n" + FUEL
    run(page)
    R.strong_countries(page), R.countries_in_text(page), R.currency_families(page)
    seen = set()
    held = [name for name, value in vars(R).items() if not name.startswith("__") and _holds_marker(value, seen)]
    assert held == []
    assert not any(hasattr(v, "cache_info") for v in vars(R).values())


def test_e1_the_memo_still_computes_the_page_facts_once_per_page(monkeypatch):
    page = "Unique memo page 4e 03.12.2026\n" + FUEL
    calls = {"country": 0, "currency": 0}
    rc, ru = R.country_in_text, R.currency_in_text
    monkeypatch.setattr(R, "country_in_text", lambda *a, **k: calls.__setitem__("country", calls["country"] + 1) or rc(*a, **k))
    monkeypatch.setattr(R, "currency_in_text", lambda *a, **k: calls.__setitem__("currency", calls["currency"] + 1) or ru(*a, **k))
    for _ in range(40):
        R.countries_in_text(page), R.strong_countries(page), R.currency_families(page)
    once_c, once_u = calls["country"], calls["currency"]
    for _ in range(40):
        R.countries_in_text(page), R.currency_families(page)
    assert (calls["country"], calls["currency"]) == (once_c, once_u) and 0 < once_c <= 70 and once_u <= 20


def test_e1_the_memo_is_bounded_and_returns_the_same_sets():
    for i in range(200):
        R.currency_families(f"page {i} 12,34 EUR")
    assert R.currency_families("x 12,34 EUR") == frozenset({"EUR"}) and R.currency_families(None) == frozenset()
    stores = [c.cell_contents for c in R._currency_families.__closure__ if isinstance(c.cell_contents, dict)]
    assert len(stores) == 1 and 0 < len(stores[0]) <= R.PAGE_MEMO_SIZE and all(isinstance(k, bytes) and len(k) == 16 for k in stores[0])


# ---- E2: behavioural cap test (41 model receipts are refused, no draft is built) lives in test_r4c.py as
# test_v12_forty_one_receipts_are_refused_before_any_draft_is_built; E2c pins today's results of three layouts.
def test_e2_print_shop_name_on_the_date_line_is_ambiguous():
    d = run("Print Shop 03.12.2026\n" + FUEL)
    assert d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check" and "date_ambiguous" in codes(d)


def test_e2_two_column_header_above_two_dates_fails_closed():
    d = run("Dátum | Splatnosť\n03.12.2026 | 10.12.2026\n" + FUEL)
    assert d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check"


def test_e2_the_cash_change_label_before_the_date_on_the_same_line_is_ambiguous_today():
    """Documented known limit: the brief expected ok, the code gives ambiguous (`Zmena` is a same-line label within 30 characters)."""
    d = run("Zmena 31,61 EUR 03.12.2026\n" + FUEL)
    assert d["fields"]["refuel_date"] is None and "date_ambiguous" in codes(d)


def test_e2_the_cash_change_after_the_date_or_on_its_own_line_never_counts():
    assert clean(run("03.12.2026 Zmena 31,61 EUR\n" + FUEL))
    assert clean(run("Zmena 31,61 EUR\n03.12.2026\n" + FUEL))


def test_r8_the_amount_memo_store_is_part_of_the_privacy_walk():
    page = f"Dátum 03.12.2026 {MARKER}\nCena 5,00 EUR\n"
    R._line_amounts(R.norm_page(page))
    assert R._MEMO_STORES and all(isinstance(k, bytes) and len(k) == 16 for s in R._MEMO_STORES for k in s)
    seen = set()
    assert not any(_holds_marker(s, seen) for s in R._MEMO_STORES)
    R.clear_page_memos()
