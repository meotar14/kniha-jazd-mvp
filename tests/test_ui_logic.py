"""Page logic checked under node, extracted from app/static/index.html. NOT run in a browser."""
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
function render() {}
function tableHtml() { return ""; }
function buildTripsQuery() { return ""; }
function visibleTripColumns() { return []; }
async function callApi(path, method = "GET", body = null) {
  calls.push({ path, method, body });
  if (path.startsWith("/trips?")) return nextRows;
  return { deleted: true };
}
"""
BULK_FUNCS = ["pruneSelectionToRows", "loadTripsFiltered", "bulkDeleteTrips"]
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
    assert out["confirms"] == ["Zmazať 1 vybraných jázd?"], out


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
    assert out["confirms"] == ["Zmazať 1 vybraných jázd? (1 vybraných jázd mimo aktuálneho zoznamu sa nezmaže.)"], out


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
    assert out["confirms"] == ["Zmazať 2 vybraných jázd?"], out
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
