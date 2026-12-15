"""Correction round 1, frontend points F1-F5, node logic only. NOT run in a browser."""
import json

from ui_helpers import needs_node, run_node

pytestmark = needs_node


def test_cr1_f1_text_that_starts_with_a_date_stays_whole_in_the_table():
    out = run_node(
        "const selectedIds = {};",
        ["escapeAttr", "esc", "formatDateSk", "formatGeneratedPill", "formatPrivatePill", "tripColumnLabel", "tableHtml"],
        """
        const rows = [{ id: 1, note: "2026-03-05 návšteva u zákazníka", name: "2026-03-05", created_at: "2026-03-05T10:20:30.123456", updated_at: "2026-03-05T10:20:30", other: "2026-03-05T10:20:30+01:00" }];
        console.log(JSON.stringify({ html: tableHtml(["note", "name", "created_at", "updated_at", "other"], rows) }));
        """,
    )
    html = out["html"]
    assert "<td class='txt'>2026-03-05 návšteva u zákazníka</td>" in html, html
    assert "<td>05.03.2026</td>" in html  # a bare date and the API's timestamps still become dd.mm.yyyy
    assert html.count("05.03.2026") == 4


def test_cr1_f1_format_date_sk_only_touches_dates_and_timestamps():
    out = run_node(
        "",
        ["formatDateSk"],
        """
        console.log(JSON.stringify(["2026-03-05 text", "x 2026-03-05", "2026-03-05", "2026-03-05T01:02:03.5", "2026-03-05T01:02:03Z"].map(formatDateSk)));
        """,
    )
    assert out == ["2026-03-05 text", "x 2026-03-05", "05.03.2026", "05.03.2026", "05.03.2026"]


REFUEL_STUBS = """
const selectedIds = { refuels: new Set(), plans: new Set(), trips: new Set() };
let refuelsCache = [], plansCache = [{ id: 1 }], tripsCache = [];
const calls = [], rendered = {};
function confirm() { return true; }
function show() {}
function showError() {}
function showError(e) { show(typeof e === "string" ? e : e.message); }
function render(id, html) { rendered[id] = html; }
function tableHtml() { return "TABLE"; }
function prepareBulkDeleteStub() {}
async function callApi(path, method = "GET", body = null) { calls.push({ path, method, body }); return { deleted: true }; }
async function loadMonthPlans() {} async function loadTripsFiltered() {}
const list_mid_refuels = { value: "" }, x_mid = { value: "" };
"""


def test_cr1_f2_deleting_a_plan_clears_the_refuels_view_and_selection():
    out = run_node(
        REFUEL_STUBS,
        ["pruneSelectionToRows", "prepareBulkDelete", "clearRefuelsView", "deletePlan", "bulkDeletePlans", "bulkDeleteRefuels"],
        """
        refuelsCache = [{ id: 5 }, { id: 6 }];
        selectedIds.refuels.add(5); selectedIds.refuels.add(6);
        await deletePlan(1);
        await bulkDeleteRefuels();
        selectedIds.plans.add(1);
        refuelsCache = [{ id: 7 }]; selectedIds.refuels.add(7);
        await bulkDeletePlans();
        await bulkDeleteRefuels();
        console.log(JSON.stringify({ refuelPosts: calls.filter(c => c.path === "/refuels/bulk-delete"), cache: refuelsCache, sel: [...selectedIds.refuels] }));
        """,
    )
    assert out == {"refuelPosts": [], "cache": [], "sel": []}, out


def test_cr1_f2_load_refuels_without_a_plan_clears_the_view():
    out = run_node(
        REFUEL_STUBS,
        ["pruneSelectionToRows", "clearRefuelsView", "loadRefuelsByMonth"],
        """
        refuelsCache = [{ id: 5 }]; selectedIds.refuels.add(5);
        await loadRefuelsByMonth();
        console.log(JSON.stringify({ cache: refuelsCache, sel: [...selectedIds.refuels] }));
        """,
    )
    assert out == {"cache": [], "sel": []}


def test_cr1_f3_storage_validator_accepts_only_known_trip_columns():
    out = run_node(
        """
        const allTripColumns = ["id", "note", "trip_date"];
        const data = { bad1: JSON.stringify([1, {}, "nonsense"]), bad2: JSON.stringify(["id", "nonsense"]), good: JSON.stringify(["note", "id"]) };
        const localStorage = { getItem(k) { return data[k] ?? null; }, setItem() {} };
        """,
        ["storageGetJson", "isKnownTripColumnList"],
        """
        const f = k => storageGetJson(k, ["default"], isKnownTripColumnList);
        console.log(JSON.stringify([f("bad1"), f("bad2"), f("good"), f("missing")]));
        """,
    )
    assert out == [["default"], ["default"], ["note", "id"], ["default"]]


def test_cr1_f3_column_selector_options_are_escaped():
    out = run_node(
        """
        const trip_column_select = { innerHTML: "" };
        let tripColumnOrder = ['"><img src=x onerror=alert(1)>'];
        let hiddenTripColumns = new Set();
        """,
        ["escapeAttr", "esc", "tripColumnLabel", "refreshTripColumnSelector"],
        "refreshTripColumnSelector(); console.log(JSON.stringify({ html: trip_column_select.innerHTML }));",
    )
    assert "<img" not in out["html"]


def test_cr1_f4_csv_header_names_are_escaped_and_lines_are_split_for_real():
    header = '<img src=x onerror=alert(1)>'
    text = f'name,{header},addr\r\nrow,1,2\r\n'
    out = run_node(
        "",
        ["escapeAttr", "esc", "csvHeaderOptions"],
        f"console.log(JSON.stringify({{ html: csvHeaderOptions({json.dumps(text)}) }}));",
    )
    html = out["html"]
    assert "<img" not in html
    assert html.count("<option") == 4  # auto-detect + 3 headers, the data row is not a header
    assert "row" not in html


def test_cr1_f4_csv_header_with_bom_and_semicolons():
    out = run_node("", ["escapeAttr", "esc", "csvHeaderOptions"], r"""console.log(JSON.stringify({ html: csvHeaderOptions("﻿nazov;adresa\n1;2") }));""")
    assert out["html"].count("<option") == 3 and "FEFF" not in out["html"] and "﻿" not in out["html"]


def test_cr1_f5_ids_in_markup_are_numbers():
    evil = "1);alert(1)//"
    out = run_node(
        """
        const selectedIds = { vehicles: new Set() };
        let vehiclesCache = [];
        const calls = [];
        function pruneSelectionToRows() {}
        function syncSelectors() {}
        let html = "";
        function render(id, h) { html = h; }
        async function callApi() { return [{ id: %s, plate_number: "X" }]; }
        """ % json.dumps(evil),
        ["escapeAttr", "esc", "formatDateSk", "formatGeneratedPill", "formatPrivatePill", "tripColumnLabel", "tableHtml", "loadVehicles"],
        "await loadVehicles(); console.log(JSON.stringify({ html }));",
    )
    import re

    handlers = re.findall(r"onclick='[^']*'", out["html"]) + re.findall(r"data-id='[^']*'", out["html"])
    assert handlers and not any("alert" in h for h in handlers), handlers


def test_cr1_f4_fill_select_escapes_server_data():
    evil = '"><img src=x onerror=alert(1)>'
    out = run_node(
        f"""
        const select = {{ value: "", innerHTML: "" }};
        const document = {{ getElementById() {{ return select; }} }};
        """,
        ["escapeAttr", "esc", "fillSelect"],
        f"""
        fillSelect("x", [{{ id: {json.dumps(evil)}, name: {json.dumps(evil)} }}], i => i.name);
        console.log(JSON.stringify({{ html: select.innerHTML }}));
        """,
    )
    assert "<img" not in out["html"], out["html"]


# ---- correction round 2 ---------------------------------------------------------------------------------------------

def _csv(text):
    return run_node("", ["escapeAttr", "esc", "csvHeaderOptions"], f"console.log(JSON.stringify({{ html: csvHeaderOptions({json.dumps(text)}) }}));")["html"]


def _values(html):
    import re

    return re.findall(r'<option value="([^"]*)">', html)


def test_cr2_quoted_headers_lose_their_quotes():
    assert _values(_csv('"name","addr"\r\nx,y')) == ["name", "addr"]


def test_cr2_quoted_header_containing_the_delimiter_is_not_split():
    assert _values(_csv('"Name, full",addr')) == ["Name, full", "addr"]


def test_cr2_delimiter_vote_ignores_delimiters_inside_quotes():
    assert _values(_csv('"a,b";c')) == ["a,b", "c"]


def test_cr2_doubled_quote_is_a_literal_quote_and_spaces_stay_in_the_value_but_not_in_the_label():
    # 0.6.6 (D3): the value is the header exactly as in the file (the server compares it character by character), the label is trimmed
    html = _csv('"say ""hi""" , b ')   # 0.7.0: a quote opens quoted text only at the start of a field, as in Python csv (see test_ui_bundle070_page)
    assert _values(html) == ["say &quot;hi&quot; ", " b "]  # a literal quote, shown escaped
    assert ">say &quot;hi&quot;</option>" in html and ">b</option>" in html


def test_cr2_trailing_delimiter_and_empty_file():
    assert _values(_csv("a;b;\n1;2;")) == ["a", "b"]
    assert _csv("") == "" and _csv("\r\n") == ""


def test_cr2_bom_and_hostile_header_stay_handled():
    html = _csv("\ufeff<img src=x onerror=alert(1)>;b")
    assert "<img" not in html and html.count("<option") == 3


def test_cr2_stored_empty_order_gives_the_default_but_empty_hidden_list_is_valid():
    out = run_node(
        """
        const allTripColumns = ["id", "note"];
        const data = { order: "[]", hidden: "[]", goodOrder: '["note","id"]' };
        const localStorage = { getItem(k) { return data[k] ?? null; }, setItem() {} };
        """,
        ["storageGetJson", "isKnownTripColumnList", "isKnownTripColumnOrder"],
        """
        console.log(JSON.stringify({
          order: storageGetJson("order", null, isKnownTripColumnOrder),
          goodOrder: storageGetJson("goodOrder", null, isKnownTripColumnOrder),
          hidden: storageGetJson("hidden", ["x"], isKnownTripColumnList),
        }));
        """,
    )
    assert out == {"order": None, "goodOrder": ["note", "id"], "hidden": []}


def test_cr2_page_uses_the_order_validator_for_the_order_key_only():
    from ui_helpers import inline_script

    script = inline_script()
    assert 'storageGetJson("tripColumnOrder", null, isKnownTripColumnOrder)' in script
    assert 'storageGetJson("hiddenTripColumns", [], isKnownTripColumnList)' in script
