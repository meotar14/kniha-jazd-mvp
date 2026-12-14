"""Quick-add of a business trip (frontend logic only, node, NO browser): prefill, round trip, one km rule, estimate,
unfiltered plan cache, save guard, duplicate warning. Synthetic data only."""
import re

from ui_helpers import INDEX_HTML, needs_node, run_node

QA_STUBS = """
function mkEl(v = "") { return { value: v, checked: false, disabled: false, textContent: "", dataset: {}, hidden: false }; }
const t_mid = mkEl(), x_mid = mkEl(), t_start = mkEl(), t_end = mkEl(), t_dist = mkEl(), t_customer = mkEl();
const t_date = mkEl(), t_date_to = mkEl(), t_note = mkEl();
let plansCache = [
  { id: 1, vehicle_id: 1, base_address: "Base Street 1, Testville" },
  { id: 2, vehicle_id: 1, base_address: "Other Base 2, Testville" },
  { id: 3, vehicle_id: 1, base_address: "" },
];
let allPlansCache = plansCache;
function pickPlan(id) { t_mid.value = String(id); applyTripStartPrefill(); }
function userTypesStart(v) { t_start.value = v; }
"""
A1_FUNCS = ["holdsUserValue", "selectedTripPlan", "applyTripStartPrefill"]
A1_PRELUDE = "const tripFormAuto = { start: '' };\n"


def _run(stubs, funcs, scenario):
    return run_node(stubs, funcs, scenario)


@needs_node
def test_selecting_a_plan_fills_the_start_address_from_its_base_address():
    out = _run(QA_STUBS + A1_PRELUDE, A1_FUNCS, "pickPlan(1); console.log(JSON.stringify({ s: t_start.value }));")
    assert out["s"] == "Base Street 1, Testville"


@needs_node
def test_switching_plan_replaces_an_untouched_prefill_but_keeps_a_typed_address():
    out = _run(QA_STUBS + A1_PRELUDE, A1_FUNCS, "pickPlan(1); pickPlan(2); console.log(JSON.stringify({ s: t_start.value }));")
    assert out["s"] == "Other Base 2, Testville"
    out = _run(QA_STUBS + A1_PRELUDE, A1_FUNCS,
               "pickPlan(1); userTypesStart('My own start'); pickPlan(2); console.log(JSON.stringify({ s: t_start.value }));")
    assert out["s"] == "My own start"


@needs_node
def test_plan_without_base_address_leaves_the_field_alone_and_equal_typed_value_is_replaced_again():
    out = _run(QA_STUBS + A1_PRELUDE, A1_FUNCS, "userTypesStart('Typed'); pickPlan(3); console.log(JSON.stringify({ s: t_start.value }));")
    assert out["s"] == "Typed"
    # typing the same text as the last prefill is not a user value: it is replaced by the next plan's base address
    out = _run(QA_STUBS + A1_PRELUDE, A1_FUNCS,
               "pickPlan(1); userTypesStart('Base Street 1, Testville'); pickPlan(2); console.log(JSON.stringify({ s: t_start.value }));")
    assert out["s"] == "Other Base 2, Testville"


def test_plan_select_is_wired_to_the_plan_change_handler():
    html = INDEX_HTML.read_text(encoding="utf-8")
    tag = next(t for t in re.findall(r"<select[^>]*>", html) if 'id="t_mid"' in t)
    assert 'onchange="onTripPlanChange()"' in tag, tag


# ---- A2 round trip + the one km rule (A3 adds the source label) ----

KM_STUBS = """
const allCustomersCache = [
  { id: 1, address: "Alpha Street 1", distance_from_base_km: 10 },
  { id: 2, address: "Beta Street 2", distance_from_base_km: 25 },
];
function mkEl(v = "") { return { value: v, checked: false, textContent: "", dataset: {} }; }
const t_customer = mkEl(), t_end = mkEl(), t_dist = mkEl(), t_roundtrip = mkEl();
t_roundtrip.checked = true;
const tripFormAuto = { start: "", km: null, oneWayKm: null };
function pick(id) { t_customer.value = id === null ? "" : String(id); onTripCustomerChange(); }
function userTypes(v) { t_dist.value = v; markTripDistanceTyped(); }
function toggle(on) { t_roundtrip.checked = on; recomputeTripKm(); }
"""
KM_FUNCS = ["holdsUserValue", "tripKmFromBasis", "recomputeTripKm", "markTripDistanceTyped", "onTripCustomerChange"]
KM_REPORT = "console.log(JSON.stringify({ dist: t_dist.value, end: t_end.value }));"


def _km(scenario):
    return run_node(KM_STUBS, KM_FUNCS, scenario + KM_REPORT)


@needs_node
def test_round_trip_is_the_default_and_doubles_the_catalog_distance():
    assert _km("pick(1);")["dist"] == "20.0"


@needs_node
def test_one_way_uses_the_catalog_distance_once():
    assert _km("t_roundtrip.checked = false; pick(1);")["dist"] == "10.0"


@needs_node
def test_toggling_the_checkbox_recomputes_the_untouched_value_both_ways():
    assert _km("pick(2); toggle(false);")["dist"] == "25.0"
    assert _km("pick(2); toggle(false); toggle(true);")["dist"] == "50.0"


@needs_node
def test_toggling_the_checkbox_keeps_a_typed_value():
    assert _km("pick(1); userTypes('33'); toggle(false);")["dist"] == "33"


@needs_node
def test_a_typed_value_equal_to_the_last_automatic_value_is_overwritten_again():
    assert _km("pick(1); userTypes('20'); toggle(false);")["dist"] == "10.0"
    assert _km("pick(1); userTypes('20.0'); pick(2);")["dist"] == "50.0"


@needs_node
def test_typed_value_survives_a_customer_change_and_a_toggle():
    assert _km("pick(1); userTypes('33'); pick(2); toggle(false);")["dist"] == "33"
