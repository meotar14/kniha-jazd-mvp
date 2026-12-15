"""Release 2 item 12: every bulk delete acts only on rows currently shown and states the real number (as trips did in
release 1). Logic cut out of app/static/index.html and run under node. NOT run in a browser."""
import json

import pytest

from ui_helpers import needs_node, run_node

pytestmark = needs_node

# entity key, bulk function, cache variable, endpoint, noun in the confirm text
CASES = [
    ("vehicles", "bulkDeleteVehicles", "vehiclesCache", "/vehicles/bulk-delete", "vybrané autá"),
    ("drivers", "bulkDeleteDrivers", "driversCache", "/drivers/bulk-delete", "vybraných vodičov"),
    ("customers", "bulkDeleteCustomers", "customersCache", "/customers/bulk-delete", "vybraných zákazníkov"),
    ("plans", "bulkDeletePlans", "plansCache", "/month-plans/bulk-delete", "vybrané plány"),
    ("refuels", "bulkDeleteRefuels", "refuelsCache", "/refuels/bulk-delete", "vybrané tankovania"),
]

STUBS = """
const selectedIds = { vehicles: new Set(), drivers: new Set(), customers: new Set(), plans: new Set(), trips: new Set(), refuels: new Set() };
let vehiclesCache = [], driversCache = [], customersCache = [], plansCache = [], tripsCache = [], refuelsCache = [];
const calls = [], confirms = [];
function confirm(m) { confirms.push(m); return true; }
function show() {}
function showError() {}
function showError(e) { show(typeof e === "string" ? e : e.message); }
function render() {}
async function callApi(path, method = "GET", body = null) { calls.push({ path, method, body }); return { deleted: true }; }
async function loadVehicles() {} async function loadDrivers() {} async function loadCustomers() {} async function loadMonthPlans() {}
async function loadTripsFiltered() {} async function loadRefuelsByMonth() {}
"""
FUNCS = ["pruneSelectionToRows", "prepareBulkDelete"]


# round 2 V6: the confirm text of the plans also says that their trips and refuels go with them (the server deletes them together)
PLAN_WARNING = " Zmažú sa aj všetky ich jazdy a tankovania. Vrátiť sa to nedá."


def _warn(key):
    return PLAN_WARNING if key == "plans" else ""


def _run(case, scenario):
    key, fn, cache, endpoint, noun = case
    return run_node(STUBS, FUNCS + [fn], scenario)


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_item12_only_visible_rows_are_sent_and_the_confirm_text_says_how_many(case):
    key, fn, cache, endpoint, noun = case
    out = _run(
        case,
        f"""
        {cache} = [{{id: 3}}, {{id: 4}}];             // after a reload only 3 and 4 are shown
        [1, 2, 3].forEach(i => selectedIds.{key}.add(i));
        await {fn}();
        console.log(JSON.stringify({{ posts: calls.filter(c => c.method === 'POST'), confirms }}));
        """,
    )
    assert [p["body"]["ids"] for p in out["posts"]] == [[3]], out
    assert out["posts"][0]["path"] == endpoint
    assert out["confirms"] == [f"Zmazať {noun} (počet: 1)? (Mimo aktuálneho zoznamu sa nezmaže: 2.)" + _warn(key)], out


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_item12_nothing_hidden_means_plain_confirm_text(case):
    key, fn, cache, endpoint, noun = case
    out = _run(
        case,
        f"""
        {cache} = [{{id: 1}}, {{id: 2}}];
        selectedIds.{key}.add(1); selectedIds.{key}.add(2);
        await {fn}();
        console.log(JSON.stringify({{ posts: calls.filter(c => c.method === 'POST'), confirms, left: [...selectedIds.{key}] }}));
        """,
    )
    assert [p["body"]["ids"] for p in out["posts"]] == [[1, 2]], out
    assert out["confirms"] == [f"Zmazať {noun} (počet: 2)?" + _warn(key)], out
    assert out["left"] == []


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_item12_selection_fully_hidden_sends_nothing(case):
    key, fn, cache, endpoint, noun = case
    out = _run(
        case,
        f"""
        {cache} = [{{id: 9}}];
        selectedIds.{key}.add(1);
        await {fn}();
        console.log(JSON.stringify({{ posts: calls.filter(c => c.method === 'POST'), confirms }}));
        """,
    )
    assert out["posts"] == [] and out["confirms"] == [], out


LOAD_STUBS = STUBS.replace("async function loadVehicles() {} async function loadDrivers() {} async function loadCustomers() {} async function loadMonthPlans() {}\nasync function loadTripsFiltered() {} async function loadRefuelsByMonth() {}", "") + """
function tableHtml() { return ""; }
function syncSelectors() {}
function visibleTripColumns() { return []; }
const customer_sort_by = { value: "" }, customer_sort_dir = { value: "" }, customer_filter_vehicle = { value: "" };
const plan_filter_year = { value: "" }, plan_filter_month = { value: "" }, plan_filter_vehicle = { value: "" }, plan_filter_driver = { value: "" };
const list_mid_refuels = { value: "5" }, x_mid = { value: "" };
let nextRows = [];
async function callApiRows() { return nextRows; }
"""


@pytest.mark.parametrize(
    "key,loader",
    [("vehicles", "loadVehicles"), ("drivers", "loadDrivers"), ("customers", "loadCustomers"), ("plans", "loadMonthPlans"), ("refuels", "loadRefuelsByMonth")],
)
def test_item12_reload_prunes_the_selection_to_the_shown_rows(key, loader):
    stubs = LOAD_STUBS.replace("async function callApi(path, method = \"GET\", body = null) { calls.push({ path, method, body }); return { deleted: true }; }", "async function callApi(path, method = 'GET', body = null) { calls.push({ path, method, body }); return nextRows; }")
    out = run_node(
        stubs,
        ["pruneSelectionToRows", loader],
        f"""
        nextRows = [{{id: 2}}, {{id: 3}}];
        [1, 2].forEach(i => selectedIds.{key}.add(i));
        await {loader}();
        console.log(JSON.stringify({{ left: [...selectedIds.{key}] }}));
        """,
    )
    assert out == {"left": [2]}, out
