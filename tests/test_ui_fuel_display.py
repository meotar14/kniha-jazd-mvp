"""Display of the informational fuel estimate in the trips table (node, NO browser). Synthetic data only."""
import re

from ui_helpers import INDEX_HTML, needs_node, run_node

STUBS = """
const selectedIds = { trips: new Set() };
let tripsCache = [];
const trips_fuel_summary = { textContent: "" };
const calls = [];
let visible = ["id", "fuel_estimate"];
let reply = [];
function visibleTripColumns() { return visible; }
function buildTripsQuery() { return "mode=all"; }
function pruneSelectionToRows() {}
function updateTripDuplicateWarning() {}
function render(id, html) { rendered = html; }
let rendered = "";
async function callApi(path) { calls.push(path); return reply; }
"""
DISPLAY_FUNCS = ["escapeAttr", "esc", "formatDateSk", "formatSkNumber", "formatFuelEstimate", "fuelSummaryText", "tripColumnLabel",
                 "formatGeneratedPill", "formatPrivatePill", "tableHtml"]

PRICED = {"litres": 6.0, "price_per_litre": 1.5, "price_date": "2026-03-02", "cost_eur": 9.0}
UNPRICED = {"litres": 6.0, "price_per_litre": None, "price_date": None, "cost_eur": None}


def _html(rows, columns=("id", "fuel_estimate")):
    import json
    out = run_node(STUBS, DISPLAY_FUNCS, f"console.log(JSON.stringify({{ html: tableHtml({json.dumps(list(columns))}, {json.dumps(rows)}) }}));")
    return out["html"]


@needs_node
def test_manual_row_shows_a_labelled_estimate_with_litres_price_and_date():
    html = _html([{"id": 1, "generated": False, "is_private": False, "fuel_estimate": PRICED}])
    assert "odhad paliva" in html and "~9,00\u00a0€" in html and "EUR" not in html
    assert "6,0\u00a0l ×\u00a01,500\u00a0€/l, tankovanie 02.03.2026" in html
    assert "Orientačný údaj, nie účtovný doklad" in html
    assert "<th class='txt'>Odhad paliva</th>" in html


@needs_node
def test_unpriced_manual_row_says_bez_ceny_and_generated_or_private_rows_show_nothing():
    html = _html([
        {"id": 1, "generated": False, "is_private": False, "fuel_estimate": UNPRICED},
        {"id": 2, "generated": True, "is_private": False, "fuel_estimate": None},
        {"id": 3, "generated": False, "is_private": True, "fuel_estimate": None},
        {"id": 4, "generated": False, "is_private": False, "fuel_estimate": {"litres": None, "price_per_litre": None, "price_date": None, "cost_eur": None}},
    ])
    cells = re.findall(r"<td(?: class='txt')?>(.*?)</td>", html)
    # id, estimate per row
    assert cells[1].startswith('<span class="fuel-est fuel-none" title="odhad paliva: bez ceny') and ">bez ceny</span>" in cells[1]
    assert cells[3] == "" and cells[5] == ""
    assert "Vozidlo nemá zadanú spotrebu" in cells[7]
    assert "[object Object]" not in html


@needs_node
def test_the_estimate_is_never_shown_without_the_word_odhad_and_text_is_escaped():
    bad = dict(PRICED, price_date="<img src=x onerror=alert(1)>")
    html = _html([{"id": 1, "generated": False, "is_private": False, "fuel_estimate": bad}])
    assert "<img" not in html
    for m in re.findall(r"<td(?: class='txt')?>(.*?)</td>", html)[1:]:
        assert "odhad" in m or m == "" or "bez ceny" in m


@needs_node
def test_summary_line_counts_unpriced_manual_rows():
    out = run_node(STUBS, DISPLAY_FUNCS, """
      const m = (cost, extra = {}) => ({ generated: false, is_private: false, fuel_estimate: { cost_eur: cost }, ...extra });
      const rows = [m(1), m(null), m(null), m(2), m(3), { generated: true, is_private: false, fuel_estimate: null },
                    { generated: false, is_private: true, fuel_estimate: null }];
      console.log(JSON.stringify({ a: fuelSummaryText(rows), b: fuelSummaryText([{ generated: true, is_private: false, fuel_estimate: null }]), c: fuelSummaryText(null), d: fuelSummaryText([]) }));
    """)
    assert "Ručné jazdy bez ceny: 2 z 5." in out["a"] and "orientačný" in out["a"]
    assert out["b"] == "" and out["c"] == "" and out["d"] == ""


@needs_node
def test_page_requests_the_flag_only_while_the_column_is_shown_and_gets_a_list_either_way():
    funcs = DISPLAY_FUNCS + ["loadTripsFiltered"]
    out = run_node(STUBS, funcs, """
      reply = [{ id: 1, generated: false, is_private: false, fuel_estimate: { cost_eur: null } }];
      await loadTripsFiltered();
      const withFlag = { call: calls[0], n: tripsCache.length, summary: trips_fuel_summary.textContent };
      visible = ["id"]; reply = [{ id: 1 }, { id: 2 }];
      await loadTripsFiltered();
      console.log(JSON.stringify({ withFlag, call2: calls[1], n2: tripsCache.length, summary2: trips_fuel_summary.textContent }));
    """)
    assert out["withFlag"]["call"] == "/trips?mode=all&fuel_estimate=true" and out["withFlag"]["n"] == 1
    assert "bez ceny: 1 z 1" in out["withFlag"]["summary"]
    assert out["call2"] == "/trips?mode=all" and out["n2"] == 2 and out["summary2"] == ""


def test_estimate_column_is_registered_and_the_summary_line_exists():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert re.search(r'const allTripColumns = \[[^\]]*"fuel_estimate"', html)
    assert 'id="trips_fuel_summary"' in html


def test_estimate_column_sits_next_to_the_distance_by_default_and_for_an_older_stored_order():
    html = INDEX_HTML.read_text(encoding="utf-8")
    cols = re.search(r'const allTripColumns = \[([^\]]*)\]', html).group(1)
    assert '"distance_km", "fuel_estimate"' in cols
    # an order stored by an older page version (no estimate column) gets it right after distance_km
    out = run_node("""
      const allTripColumns = ["id", "distance_km", "fuel_estimate", "generated", "note"];
      let tripColumnOrder = ["note", "id", "distance_km", "generated"];
    """, [], """
      allTripColumns.forEach((c, i) => {
        if (tripColumnOrder.includes(c)) return;
        const prev = i > 0 ? tripColumnOrder.indexOf(allTripColumns[i - 1]) : -1;
        if (prev >= 0) tripColumnOrder.splice(prev + 1, 0, c); else tripColumnOrder.push(c);
      });
      console.log(JSON.stringify(tripColumnOrder));
    """)
    assert out == ["note", "id", "distance_km", "fuel_estimate", "generated"]
    assert "tripColumnOrder.splice(prev + 1, 0, c)" in html


def _fuel(row_fuel):
    out = run_node(STUBS, DISPLAY_FUNCS, "console.log(JSON.stringify({ html: formatFuelEstimate(%s) }));" % __import__("json").dumps(
        {"generated": False, "is_private": False, "fuel_estimate": row_fuel}))
    return out["html"]


@needs_node
def test_amount_is_a_readable_figure_outside_small_and_uses_the_euro_sign():
    html = _fuel(PRICED)
    amount = re.search(r'<strong class="fuel-amount">([^<]*)</strong>', html)
    assert amount and amount.group(1) == "~9,00\u00a0€"
    assert not re.search(r"<small[^>]*>[^<]*~9,00", html)          # the figure is never inside a small element
    assert re.search(r'<span class="fuel-label">odhad paliva</span>', html)   # still marked as an estimate
    assert re.search(r'<small class="fuel-calc">6,0\u00a0l ×\u00a01,500\u00a0€/l, tankovanie 02\.03\.2026</small>', html)
    assert 'title="odhad paliva: 6,0\u00a0l ×\u00a01,500\u00a0€/l, tankovanie 02.03.2026. Orientačný údaj, nie účtovný doklad."' in html


@needs_node
def test_bez_ceny_is_not_small_and_keeps_its_tooltip():
    html = _fuel(UNPRICED)
    assert "<small" not in html and 'class="fuel-est fuel-none"' in html and ">bez ceny</span>" in html
    assert "Orientačný údaj, nie účtovný doklad." in html


def test_css_sizes_amount_at_least_15px_semibold_and_calculation_small():
    css = INDEX_HTML.read_text(encoding="utf-8")
    amount = re.search(r"\.fuel-est \.fuel-amount \{([^}]*)\}", css).group(1)
    assert int(re.search(r"font-size: (\d+)px", amount).group(1)) >= 17     # the size of the km figure (18 px)
    assert int(re.search(r"font-weight: (\d+)", amount).group(1)) >= 600 and "color: var(--ink)" in amount
    assert "white-space: nowrap" in re.search(r"\.fuel-est \.fuel-label \{([^}]*)\}", css).group(1)
    none = re.search(r"\.fuel-est\.fuel-none \{([^}]*)\}", css).group(1)
    assert int(re.search(r"font-size: (\d+)px", none).group(1)) >= 15
    assert "var(--fs-small)" in re.search(r"\.fuel-calc \{([^}]*)\}", css).group(1)


@needs_node
def test_month_row_does_not_wrap_the_estimate_in_small_and_label_keeps_amount_and_word():
    from test_ui_guide import _list
    html = _list("""
      const rec = { kind: "trip", date: "2026-11-27", row: { id: 4, trip_date: "2026-11-27", start_address: "A", end_address: "B", distance_km: 308, generated: false, is_private: false,
        fuel_estimate: { litres: 12.5, price_per_litre: 1.659, price_date: "2026-11-20", cost_eur: 20.74 } } };
      console.log(JSON.stringify({ html: recordHtml(rec) }));
    """)["html"]
    assert '<span class="fuel"><span class="fuel-est"' in html and "<small><span" not in html
    label = re.search(r'aria-label="([^"]*)"', html).group(1)
    assert "odhad paliva" in label and "~20,74 €" in label   # the label text is whitespace-normalised
