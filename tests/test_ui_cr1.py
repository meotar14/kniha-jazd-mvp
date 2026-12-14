"""Correction round 1, frontend points F1-F5, node logic only. NOT run in a browser."""
import json

from ui_helpers import needs_node, run_node

pytestmark = needs_node


def test_cr1_f1_text_that_starts_with_a_date_stays_whole_in_the_table():
    out = run_node(
        "const selectedIds = {};",
        ["escapeAttr", "esc", "formatDateSk", "formatGeneratedPill", "formatPrivatePill", "tableHtml"],
        """
        const rows = [{ id: 1, note: "2026-03-05 návšteva u zákazníka", name: "2026-03-05", created_at: "2026-03-05T10:20:30.123456", updated_at: "2026-03-05T10:20:30", other: "2026-03-05T10:20:30+01:00" }];
        console.log(JSON.stringify({ html: tableHtml(["note", "name", "created_at", "updated_at", "other"], rows) }));
        """,
    )
    html = out["html"]
    assert "<td>2026-03-05 návšteva u zákazníka</td>" in html, html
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
        ["escapeAttr", "esc", "refreshTripColumnSelector"],
        "refreshTripColumnSelector(); console.log(JSON.stringify({ html: trip_column_select.innerHTML }));",
    )
    assert "<img" not in out["html"]


def test_cr1_f4_csv_header_names_are_escaped_and_lines_are_split_for_real():
    header = '"><img src=x onerror=alert(1)>'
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
        ["escapeAttr", "esc", "formatDateSk", "formatGeneratedPill", "formatPrivatePill", "tableHtml", "loadVehicles"],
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
