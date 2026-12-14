"""Page logic checked under node, extracted from app/static/index.html. NOT run in a browser."""
import re

from ui_helpers import needs_node, run_node

pytestmark = needs_node

BULK_STUBS = """
const selectedIds = { trips: new Set() };
let tripsCache = [];
let nextRows = [];
const calls = [];
const confirms = [];
function confirm(m) { confirms.push(m); return true; }
function show() {}
function showError() {}
function showError(e) { show(typeof e === "string" ? e : e.message); }
function render() {}
function tableHtml() { return ""; }
function buildTripsQuery() { return ""; }
function updateTripDuplicateWarning() {}
const trips_fuel_summary = { textContent: "" };
function visibleTripColumns() { return []; }
async function callApi(path, method = "GET", body = null) {
  calls.push({ path, method, body });
  if (path.startsWith("/trips?")) return nextRows;
  return { deleted: true };
}
"""
BULK_FUNCS = ["pruneSelectionToRows", "fuelSummaryText", "loadTripsFiltered", "bulkDeleteTrips"]
REPORT = "console.log(JSON.stringify({ posts: calls.filter(c => c.method === 'POST'), confirms, left: [...selectedIds.trips].sort() }));"


def test_f03_bulk_delete_sends_only_rows_still_visible_after_filter_change():
    out = run_node(
        BULK_STUBS,
        BULK_FUNCS,
        f"""
        nextRows = [{{id: 1}}, {{id: 2}}, {{id: 3}}];
        await loadTripsFiltered();
        [1, 2, 3].forEach(i => selectedIds.trips.add(i));
        nextRows = [{{id: 3}}];            // the filter or the month changed: only trip 3 is still shown
        await loadTripsFiltered();
        await bulkDeleteTrips();
        {REPORT}
        """,
    )
    assert out["posts"] == [{"path": "/trips/bulk-delete", "method": "POST", "body": {"ids": [3]}}], out
    assert out["confirms"] == ["Zmazať vybrané jazdy (počet: 1)?"], out


def test_f03_stale_selection_without_reload_is_still_limited_to_visible_rows():
    out = run_node(
        BULK_STUBS,
        BULK_FUNCS,
        f"""
        nextRows = [{{id: 3}}, {{id: 4}}];
        await loadTripsFiltered();
        selectedIds.trips.add(3); selectedIds.trips.add(99);   // 99 is not shown (selection set out of sync)
        await bulkDeleteTrips();
        {REPORT}
        """,
    )
    assert [p["body"]["ids"] for p in out["posts"]] == [[3]], out
    assert out["confirms"] == ["Zmazať vybrané jazdy (počet: 1)? (Mimo aktuálneho zoznamu sa nezmaže: 1.)"], out


def test_f03_all_selected_rows_visible_are_all_deleted_and_nothing_hidden_means_no_extra_text():
    out = run_node(
        BULK_STUBS,
        BULK_FUNCS,
        f"""
        nextRows = [{{id: 1}}, {{id: 2}}, {{id: 3}}];
        await loadTripsFiltered();
        selectedIds.trips.add(1); selectedIds.trips.add(2);
        await bulkDeleteTrips();
        {REPORT}
        """,
    )
    assert [p["body"]["ids"] for p in out["posts"]] == [[1, 2]], out
    assert out["confirms"] == ["Zmazať vybrané jazdy (počet: 2)?"], out
    assert out["left"] == [], out


def test_f03_nothing_visible_selected_sends_nothing():
    out = run_node(
        BULK_STUBS,
        BULK_FUNCS,
        f"""
        nextRows = [{{id: 1}}];
        await loadTripsFiltered();
        selectedIds.trips.add(1);
        nextRows = [];
        await loadTripsFiltered();
        await bulkDeleteTrips();
        {REPORT}
        """,
    )
    assert out["posts"] == [] and out["confirms"] == [], out


# ---- onTripCustomerChange: stale km after switching customer (not run in a browser) ----

KM_STUBS = """
const allCustomersCache = [
  { id: 1, address: "Alpha Street 1", distance_from_base_km: 10 },
  { id: 2, address: "Beta Street 2", distance_from_base_km: 25 },
];
function mkEl(v = "") { return { value: v, checked: false, textContent: "", dataset: {} }; }
const t_customer = mkEl(), t_end = mkEl(), t_dist = mkEl(), t_roundtrip = mkEl(), t_dist_source = mkEl();
const t_mid = mkEl(), x_mid = mkEl(), t_date = mkEl(), t_dup_warn = mkEl(), t_estimate_msg = mkEl();
let tripsCache = [];
let tripEstimateSeq = 0;
t_roundtrip.checked = true;
const tripFormAuto = { start: "", km: null, oneWayKm: null, source: "" };
function pick(id) { t_customer.value = id === null ? "" : String(id); onTripCustomerChange(); }
function userTypes(v) { t_dist.value = v; markTripDistanceTyped(); }  // an input event
"""
KM_FUNCS = ["holdsUserValue", "isoDatePart", "updateTripDuplicateWarning", "dropEstimate", "tripKmFromBasis", "updateTripKmSource", "recomputeTripKm", "markTripDistanceTyped", "syncTripKmBasis", "onTripCustomerChange"]
KM_REPORT = "console.log(JSON.stringify({ dist: t_dist.value, end: t_end.value }));"


def test_switching_customer_replaces_a_km_value_the_user_did_not_type():
    out = run_node(KM_STUBS, KM_FUNCS, f"pick(1); pick(2); {KM_REPORT}")
    assert out == {"dist": "50.0", "end": "Beta Street 2"}, out


def test_switching_customer_keeps_a_km_value_the_user_typed():
    out = run_node(KM_STUBS, KM_FUNCS, f"pick(1); userTypes('33'); pick(2); {KM_REPORT}")
    assert out == {"dist": "33", "end": "Beta Street 2"}, out


def test_typed_km_before_any_customer_is_kept():
    out = run_node(KM_STUBS, KM_FUNCS, f"userTypes('7.5'); pick(1); pick(2); {KM_REPORT}")
    assert out["dist"] == "7.5", out


def test_edit_of_an_auto_filled_value_counts_as_typed():
    out = run_node(KM_STUBS, KM_FUNCS, f"pick(1); userTypes('21.5'); pick(2); {KM_REPORT}")
    assert out["dist"] == "21.5", out


def test_emptied_field_is_filled_again_and_deselecting_clears_only_an_auto_value():
    out = run_node(KM_STUBS, KM_FUNCS, f"pick(1); userTypes(''); pick(2); {KM_REPORT}")
    assert out["dist"] == "50.0", out
    out = run_node(KM_STUBS, KM_FUNCS, f"pick(1); pick(null); {KM_REPORT}")
    assert out["dist"] == "", out
    out = run_node(KM_STUBS, KM_FUNCS, f"pick(1); userTypes('12'); pick(null); {KM_REPORT}")
    assert out["dist"] == "12", out


def test_t_dist_input_is_wired_to_markTripDistanceTyped(client):
    """The node tests call the function directly; this checks the served page really wires it to the input."""
    html = client.get("/ui").text
    tag = next(t for t in re.findall(r"<input[^>]*>", html) if 'id="t_dist"' in t)
    assert 'oninput="markTripDistanceTyped()"' in tag, tag
