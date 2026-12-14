"""Quick-add of a business trip (frontend logic only, node, NO browser): prefill, round trip, one km rule, estimate,
unfiltered plan cache, save guard, duplicate warning. Synthetic data only."""
import json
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
  { id: 3, address: "Zero Street 3", distance_from_base_km: 0 },
  { id: 4, address: "Negative Street 4", distance_from_base_km: -5 },
  { id: 5, address: "Text Street 5", distance_from_base_km: "abc" },
];
function mkEl(v = "") { return { value: v, checked: false, disabled: false, textContent: "", dataset: {} }; }
const t_customer = mkEl(), t_end = mkEl(), t_dist = mkEl(), t_roundtrip = mkEl(), t_dist_source = mkEl();
const t_mid = mkEl(), x_mid = mkEl(), t_date = mkEl(), t_dup_warn = mkEl(), t_estimate_msg = mkEl();
let tripsCache = [];
let tripEstimateSeq = 0;
t_roundtrip.checked = true;
const tripFormAuto = { start: "", km: null, oneWayKm: null, source: "" };
function pick(id) { t_customer.value = id === null ? "" : String(id); onTripCustomerChange(); }
function userTypes(v) { t_dist.value = v; markTripDistanceTyped(); }
function toggle(on) { t_roundtrip.checked = on; recomputeTripKm(); }
"""
KM_FUNCS = ["holdsUserValue", "isoDatePart", "updateTripDuplicateWarning", "dropEstimate", "tripKmFromBasis", "updateTripKmSource", "recomputeTripKm", "markTripDistanceTyped", "syncTripKmBasis", "onTripCustomerChange"]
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


# ---- A3 the source of the km value is shown in plain Slovak ----

def _src(scenario):
    return run_node(KM_STUBS, KM_FUNCS, scenario + "console.log(JSON.stringify({ src: t_dist_source.textContent, dist: t_dist.value }));")


@needs_node
def test_source_label_catalog_manual_and_empty():
    assert _src("pick(1);")["src"] == "z číselníka zákazníkov"
    assert _src("pick(1); userTypes('33');")["src"] == "zadané ručne"
    assert _src("")["src"] == ""
    assert _src("userTypes('7');")["src"] == "zadané ručne"


@needs_node
def test_typing_the_automatic_value_again_goes_back_to_the_catalog_label_and_deselecting_clears_label_and_value():
    assert _src("pick(1); userTypes('33'); userTypes('20');")["src"] == "z číselníka zákazníkov"
    out = _src("pick(1); pick(null);")
    assert out == {"src": "", "dist": ""}


@needs_node
def test_estimate_source_survives_deselecting_a_customer_and_a_manual_value_keeps_its_label_after_toggle():
    out = _src("tripFormAuto.oneWayKm = 12; tripFormAuto.source = 'estimate'; recomputeTripKm();")
    assert out == {"src": "odhad vzdialenosti", "dist": "24.0"}
    out = _src("tripFormAuto.oneWayKm = 12; tripFormAuto.source = 'estimate'; recomputeTripKm(); pick(null); toggle(false);")
    assert out == {"src": "odhad vzdialenosti", "dist": "12.0"}
    out = _src("pick(1); userTypes('33'); toggle(false);")
    assert out == {"src": "zadané ručne", "dist": "33"}


@needs_node
def test_plan_change_that_drops_the_customer_reruns_the_km_rule():
    # fillSelect resets t_customer to the placeholder when the new vehicle's catalog lacks the customer
    out = _src("pick(1); t_customer.value = ''; syncTripKmBasis();")
    assert out == {"src": "", "dist": ""}
    out = _src("pick(1); userTypes('33'); t_customer.value = ''; syncTripKmBasis();")
    assert out == {"src": "zadané ručne", "dist": "33"}


def test_page_has_the_roundtrip_checkbox_and_the_source_line():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert re.search(r'<input id="t_roundtrip" type="checkbox"[^>]*\bchecked\b[^>]*onchange="recomputeTripKm\(\)"', html)
    assert 'id="t_dist_source"' in html and "Cesta tam a späť" in html


# ---- A4 explicit estimate; a failure never blocks saving ----

EST_STUBS = KM_STUBS + """
const t_start = mkEl(), t_date_to = mkEl(), t_note = mkEl();
const t_estimate = mkEl();
const plansCache = [{ id: 1, base_address: "Base Street 1, Testville" }];
const allPlansCache = plansCache;
const calls = [];
let estimateBehaviour = null;   // function () -> payload, or throws
async function callApi(path, method = "GET", body = null) {
  calls.push({ path, method, body });
  if (path.startsWith("/distance-estimate")) return estimateBehaviour();
  return { id: 99, distance_km: body && body.distance_km };
}
const messages = [];
function show(m) { messages.push(m); }
function showError(e) { show(typeof e === "string" ? e : e.message); }
function flashSaved() {}
let reloads = 0;
async function loadTripsFiltered() { reloads += 1; }
const t_save = mkEl();
let tripSaving = false;
"""
EST_FUNCS = KM_FUNCS + ["formatNumberSk", "selectedTripPlan", "applyTripStartPrefill", "resetTripForm", "onTripEndTyped", "estimateFailureText", "estimateTripDistance", "createTrip"]


def _est(scenario):
    return run_node(EST_STUBS, EST_FUNCS, scenario)


@needs_node
def test_estimate_fills_the_km_marks_the_source_and_names_the_destination():
    out = _est("""
      estimateBehaviour = () => ({ one_way_km: 12.3, roundtrip_km: 24.6 });
      t_mid.value = "1";
      t_end.value = "Far Place 5";
      await estimateTripDistance();
      console.log(JSON.stringify({ dist: t_dist.value, src: t_dist_source.textContent, msg: t_estimate_msg.textContent, call: calls[0].path }));
    """)
    assert out["dist"] == "24.6" and out["src"] == "odhad vzdialenosti"
    assert "Far Place 5" in out["msg"]
    assert "base_address=Base%20Street%201%2C%20Testville" in out["call"] and "destination_address=Far%20Place%205" in out["call"]


@needs_node
def test_estimate_respects_the_round_trip_checkbox_and_a_new_destination_drops_the_estimate():
    out = _est("""
      estimateBehaviour = () => ({ one_way_km: 12.3 });
      t_mid.value = "1";
      t_roundtrip.checked = false; t_end.value = "Far Place 5";
      await estimateTripDistance();
      const one = t_dist.value;
      onTripEndTyped();
      console.log(JSON.stringify({ one, after: t_dist.value, src: t_dist_source.textContent }));
    """)
    assert out == {"one": "12.3", "after": "", "src": ""}


@needs_node
def test_estimate_failure_gives_a_short_message_leaves_the_form_usable_and_saving_still_works():
    for failure, expected in [("Chyba 502: x", "nie je dostupný"), ("Chyba 504: x", "nie je dostupný"), ("Chyba 404: x", "nenašla"),
                              ("Failed to fetch", "nie je dostupný")]:
        out = _est(f"""
          estimateBehaviour = () => {{ throw new Error({failure!r}); }};
          t_end.value = "Far Place 5"; t_dist.value = "44"; t_start.value = "Base Street 1, Testville"; t_date.value = "2026-03-02";
          t_mid.value = "1";
          await estimateTripDistance();
          const msg = t_estimate_msg.textContent, kmAfter = t_dist.value, disabled = t_estimate.disabled;
          await createTrip();
          const post = calls.find(c => c.method === "POST");
          console.log(JSON.stringify({{ msg, kmAfter, disabled, saved: post ? post.body.distance_km : null }}));
        """)
        assert expected in out["msg"], (failure, out)
        assert out["kmAfter"] == "44" and out["disabled"] is False and out["saved"] == 44, (failure, out)


@needs_node
def test_estimate_needs_a_destination_and_never_calls_the_service_without_one():
    out = _est("""
      estimateBehaviour = () => ({ one_way_km: 5 });
      t_mid.value = "1";
      await estimateTripDistance();
      console.log(JSON.stringify({ n: calls.length, msg: t_estimate_msg.textContent }));
    """)
    assert out["n"] == 0 and "cieľ" in out["msg"]


def test_estimate_is_a_button_not_a_keystroke_handler():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'onclick="estimateTripDistance()"' in html and "Odhadnúť vzdialenosť" in html
    t_end = next(t for t in re.findall(r"<input[^>]*>", html) if 'id="t_end"' in t)
    assert "estimateTripDistance" not in t_end


# ---- A5 plan selectors and edit dialogs use a plan list that the plans-tab filters do not narrow ----

PLAN_1 = {"id": 1, "vehicle_id": 11, "month_name": "Január", "year": 2026, "vehicle_plate_number": "XX111XX", "driver_name": "Test A"}
PLAN_2 = {"id": 2, "vehicle_id": 22, "month_name": "Február", "year": 2026, "vehicle_plate_number": "XX222XX", "driver_name": "Test B"}

EDIT_PLAN_STUBS = f"""
let captured = {{}};
function openFormModal(title, html, onSubmit) {{ captured = {{ html, onSubmit }}; }}
const customerArgs = [];
function customersForVehicle(v) {{ customerArgs.push(v); return []; }}
// the plans-tab filter shows only plan 2; the trip and the refuel belong to plan 1
const plansCache = [{json.dumps(PLAN_2)}];
const allPlansCache = [{json.dumps(PLAN_1)}, {json.dumps(PLAN_2)}];
const tripsCache = [{{ id: 7, month_plan_id: 1, customer_id: null, trip_date: "2026-01-05", trip_end_date: null, start_address: "A", end_address: "B", distance_km: 5, note: null }}];
const refuelsCache = [{{ id: 8, month_plan_id: 1, refuel_date: "2026-01-05", liters: 10, total_price_eur: 15, location_city: null, is_foreign: false, odometer_km: null }}];
"""


@needs_node
def test_edit_trip_dialog_shows_the_trips_plan_even_when_the_plans_list_is_filtered():
    out = run_node(EDIT_PLAN_STUBS, ["escapeAttr", "isoDatePart", "editTrip"], """
      await editTrip(7);
      console.log(JSON.stringify({ html: captured.html, args: customerArgs }));
    """)
    assert re.search(r'<option value="1" selected>Január 2026 \| XX111XX \| Test A</option>', out["html"]), out["html"]
    assert out["args"] == [11]   # the customer list is the catalog of the trip's own vehicle


@needs_node
def test_edit_refuel_dialog_shows_the_refuels_plan_even_when_the_plans_list_is_filtered():
    out = run_node(EDIT_PLAN_STUBS, ["escapeAttr", "isoDatePart", "editRefuel"], """
      await editRefuel(8);
      console.log(JSON.stringify({ html: captured.html }));
    """)
    assert re.search(r'<option value="1" selected>Január 2026 \| XX111XX \| Test A</option>', out["html"]), out["html"]


LOAD_PLANS_STUBS = """
const plan_filter_year = { value: "" }, plan_filter_month = { value: "" }, plan_filter_vehicle = { value: "" }, plan_filter_driver = { value: "" };
let plansCache = [], allPlansCache = [];
const urls = [];
const ALL = [{ id: 1 }, { id: 2 }];
async function callApi(path) { urls.push(path); return path.includes("year=") ? [{ id: 2 }] : ALL; }
const selectedIds = { plans: new Set() };
function pruneSelectionToRows() {}
function render() {}
function tableHtml() { return ""; }
function syncSelectors() {}
"""


@needs_node
def test_load_month_plans_keeps_an_unfiltered_list_next_to_the_filtered_table():
    out = run_node(LOAD_PLANS_STUBS, ["loadMonthPlans"], """
      plan_filter_year.value = "2026";
      await loadMonthPlans();
      console.log(JSON.stringify({ shown: plansCache.map(p => p.id), all: allPlansCache.map(p => p.id), urls }));
    """)
    assert out["shown"] == [2] and out["all"] == [1, 2]
    assert out["urls"][-1] == "/month-plans"


@needs_node
def test_load_month_plans_without_a_filter_needs_one_request():
    out = run_node(LOAD_PLANS_STUBS, ["loadMonthPlans"], """
      await loadMonthPlans();
      console.log(JSON.stringify({ all: allPlansCache.map(p => p.id), n: urls.length }));
    """)
    assert out == {"all": [1, 2], "n": 1}


# ---- A6 save guard and form reset ----

FILLED = """
  t_mid.value = "1"; applyTripStartPrefill();
  t_date.value = "2026-03-02"; t_date_to.value = "2026-03-03"; t_customer.value = "1"; onTripCustomerChange();
  t_note.value = "Test note"; t_roundtrip.checked = false; recomputeTripKm();
"""


@needs_node
def test_successful_save_disables_the_button_while_running_then_resets_the_form_and_keeps_plan_and_date():
    out = _est(FILLED + """
      let disabledDuringCall = null;
      const base = callApi;
      callApi = async (path, method, body) => { if (method === "POST") disabledDuringCall = t_save.disabled; return base(path, method, body); };
      await createTrip();
      console.log(JSON.stringify({ disabledDuringCall, disabledAfter: t_save.disabled, reloads,
        form: { customer: t_customer.value, to: t_date_to.value, dist: t_dist.value, start: t_start.value, end: t_end.value,
                note: t_note.value, round: t_roundtrip.checked, date: t_date.value, plan: t_mid.value, src: t_dist_source.textContent } }));
    """)
    assert out["disabledDuringCall"] is True and out["disabledAfter"] is False and out["reloads"] == 1
    assert out["form"] == {"customer": "", "to": "", "dist": "", "start": "Base Street 1, Testville", "end": "", "note": "",
                           "round": True, "date": "2026-03-02", "plan": "1", "src": ""}


@needs_node
def test_a_second_click_while_the_request_runs_does_not_send_a_second_trip():
    out = _est(FILLED + """
      let release; const gate = new Promise(r => { release = r; });
      const base = callApi;
      callApi = async (path, method, body) => { if (method === "POST") await gate; return base(path, method, body); };
      const first = createTrip();
      await createTrip();          // double click
      release();
      await first;
      console.log(JSON.stringify({ posts: calls.filter(c => c.method === "POST").length }));
    """)
    assert out["posts"] == 1


@needs_node
def test_failed_save_keeps_every_value_and_enables_the_button_again():
    out = _est(FILLED + """
      callApi = async () => { throw new Error("Chyba 400: trip_date must be inside selected month plan"); };
      await createTrip();
      console.log(JSON.stringify({ disabled: t_save.disabled, dist: t_dist.value, end: t_end.value, note: t_note.value,
        round: t_roundtrip.checked, to: t_date_to.value, customer: t_customer.value, last: messages[messages.length - 1], reloads }));
    """)
    assert out["disabled"] is False and out["dist"] == "10.0" and out["end"] == "Alpha Street 1" and out["note"] == "Test note"
    assert out["round"] is False and out["to"] == "2026-03-03" and out["customer"] == "1" and out["reloads"] == 0
    assert "Chyba 400" in out["last"]


@needs_node
def test_missing_date_sends_nothing_and_leaves_the_button_enabled():
    out = _est("""
      t_mid.value = "1";
      await createTrip();
      console.log(JSON.stringify({ posts: calls.length, disabled: t_save.disabled }));
    """)
    assert out == {"posts": 0, "disabled": False}


@needs_node
def test_a_failing_reload_after_a_saved_trip_does_not_undo_the_reset_and_unlocks_the_button():
    out = _est(FILLED + """
      loadTripsFiltered = async () => { throw new Error("Chyba 500: x"); };
      await createTrip();
      console.log(JSON.stringify({ disabled: t_save.disabled, dist: t_dist.value, last: messages[messages.length - 1] }));
    """)
    assert out["disabled"] is False and out["dist"] == "" and "Chyba 500" in out["last"]


def test_save_button_has_an_id_for_the_guard():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert '<button id="t_save" onclick="createTrip()">Uložiť jazdu</button>' in html


# ---- A7 duplicate warning (non-blocking) ----

DUP_SETUP = """
  tripsCache = [{ id: 5, month_plan_id: 1, customer_id: 1, trip_date: "2026-03-02", generated: false },
                { id: 6, month_plan_id: 1, customer_id: 2, trip_date: "2026-03-03", generated: true }];
  t_mid.value = "1"; t_date.value = "2026-03-02";
"""
DUP_TEXT = "Pre tento deň a zákazníka už jazda existuje"


def _dup(scenario):
    return _est(DUP_SETUP + scenario + "console.log(JSON.stringify({ w: t_dup_warn.textContent }));")


@needs_node
def test_same_day_and_customer_in_the_loaded_trips_shows_a_warning():
    assert DUP_TEXT in _dup("pick(1);")["w"]


@needs_node
def test_other_customer_other_day_other_plan_or_no_customer_shows_no_warning():
    assert _dup("pick(2);")["w"] == ""
    assert _dup("pick(null);")["w"] == ""
    assert _dup("t_date.value = '2026-03-04'; pick(1);")["w"] == ""
    assert _dup("t_mid.value = '2'; pick(1);")["w"] == ""
    assert _dup("pick(1); pick(2);")["w"] == ""


@needs_node
def test_the_warning_does_not_block_saving_and_is_gone_after_the_reset():
    out = _est(DUP_SETUP + """
      t_start.value = "Base Street 1, Testville"; t_end.value = "Alpha Street 1"; t_dist.value = "20";
      pick(1);
      const warned = t_dup_warn.textContent;
      await createTrip();
      console.log(JSON.stringify({ warned, posts: calls.filter(c => c.method === "POST").length, after: t_dup_warn.textContent }));
    """)
    assert DUP_TEXT in out["warned"] and out["posts"] == 1 and out["after"] == ""


def test_date_and_warning_line_are_wired_in_the_page():
    html = INDEX_HTML.read_text(encoding="utf-8")
    tag = next(t for t in re.findall(r"<input[^>]*>", html) if 'id="t_date"' in t)
    assert 'onchange="updateTripDuplicateWarning()"' in tag
    assert 'id="t_dup_warn"' in html
    assert "confirm(" not in re.search(r"async function createTrip\(\)(.*?)\n      }\n", html, re.S).group(1)


# ---- C1 a late estimate answer must not be applied to another destination or to a reset form ----

LATE_SETUP = """
  t_mid.value = "1"; t_end.value = "Place A"; t_start.value = "Base Street 1, Testville";
  let release;
  estimateBehaviour = () => new Promise(r => { release = r; });
  const pending = estimateTripDistance();
"""
LATE_REPORT = "console.log(JSON.stringify({ km: t_dist.value, src: t_dist_source.textContent, msg: t_estimate_msg.textContent, btn: t_estimate.disabled }));"


@needs_node
def test_late_estimate_after_the_destination_changed_is_ignored():
    out = _est(LATE_SETUP + """
      t_end.value = "Place B"; onTripEndTyped();
      release({ one_way_km: 12.3 }); await pending;
    """ + LATE_REPORT)
    assert out["km"] == "" and out["src"] == "" and "Place A" not in out["msg"] and out["btn"] is False


@needs_node
def test_late_estimate_after_the_form_was_reset_is_ignored():
    out = _est(LATE_SETUP + """
      t_date.value = "2026-03-02"; t_dist.value = "5";
      await createTrip();
      release({ one_way_km: 12.3 }); await pending;
    """ + LATE_REPORT)
    assert out["km"] == "" and out["src"] == "" and out["msg"] == ""


@needs_node
def test_estimate_for_the_still_current_destination_is_applied():
    out = _est(LATE_SETUP + "release({ one_way_km: 12.3 }); await pending;" + LATE_REPORT)
    assert out["km"] == "24.6" and out["src"] == "odhad vzdialenosti" and "Place A" in out["msg"]


# ---- C2 a customer with an unknown (0, negative, non-numeric) distance gives no catalog basis ----

@needs_node
def test_customer_without_a_usable_distance_leaves_the_field_empty_and_unlabelled():
    for cid, address in ((3, "Zero Street 3"), (4, "Negative Street 4"), (5, "Text Street 5")):
        out = _src(f"pick({cid});")
        assert out == {"src": "", "dist": ""}, (cid, out)
        assert _km(f"pick({cid});")["end"] == address   # the address is still filled in


@needs_node
def test_switching_from_a_normal_to_an_unknown_distance_clears_the_automatic_value_but_keeps_a_typed_one():
    assert _src("pick(1); pick(3);") == {"src": "", "dist": ""}
    assert _src("pick(1); userTypes('33'); pick(3);") == {"src": "zadané ručne", "dist": "33"}
    assert _src("pick(3); pick(1);") == {"src": "z číselníka zákazníkov", "dist": "20.0"}


@needs_node
def test_unknown_distance_customer_then_estimate_still_works_and_toggle_follows_the_estimate():
    out = _src("pick(3); tripFormAuto.oneWayKm = 12; tripFormAuto.source = 'estimate'; recomputeTripKm(); toggle(false);")
    assert out == {"src": "odhad vzdialenosti", "dist": "12.0"}


# ---- C4 plan change that drops the customer clears that customer's address, not a typed destination ----

PLAN_CHANGE_FUNCS = KM_FUNCS + ["selectedTripPlan", "applyTripStartPrefill", "onTripPlanChange"]
PLAN_CHANGE_STUBS = KM_STUBS + """
const t_start = mkEl();
let plansCache = [{ id: 1, base_address: "Base Street 1, Testville" }, { id: 2, base_address: "Other Base 2, Testville" }];
let allPlansCache = plansCache;
// the new plan's vehicle has another catalog: fillSelect would leave the customer select empty
let dropCustomer = true;
function syncSelectors() { if (dropCustomer) t_customer.value = ""; }
"""


def _plan_change(scenario):
    return run_node(PLAN_CHANGE_STUBS, PLAN_CHANGE_FUNCS, scenario + "console.log(JSON.stringify({ end: t_end.value, dist: t_dist.value, cust: t_customer.value }));")


@needs_node
def test_plan_change_that_drops_the_customer_clears_the_old_customers_address():
    out = _plan_change("t_mid.value = '1'; pick(1); t_mid.value = '2'; onTripPlanChange();")
    assert out == {"end": "", "dist": "", "cust": ""}


@needs_node
def test_plan_change_keeps_a_destination_the_user_typed_or_changed():
    out = _plan_change("t_mid.value = '1'; pick(1); t_end.value = 'My own place'; t_mid.value = '2'; onTripPlanChange();")
    assert out["end"] == "My own place" and out["dist"] == ""


@needs_node
def test_plan_change_that_keeps_the_customer_keeps_the_address():
    out = _plan_change("dropCustomer = false; t_mid.value = '1'; pick(1); t_mid.value = '2'; onTripPlanChange();")
    assert out == {"end": "Alpha Street 1", "dist": "20.0", "cust": "1"}


# ---- C6 generateMonth writes the private-km flag into BOTH plan caches ----

@needs_node
def test_generate_month_updates_the_plan_in_the_unfiltered_cache_too():
    out = run_node("""
      const x_mid = { value: "1" }, x_private_km = { checked: true }, generate_btn = { disabled: false }, generate_label = { textContent: "" };
      let plansCache = [{ id: 1, private_km_enabled: false }];
      let allPlansCache = [{ id: 1, private_km_enabled: false }, { id: 2, private_km_enabled: false }];   // a plan filter is active: other objects
      async function callApi() { return { generated_trips: 0 }; }
      function show() {}
      function showError() {}
      async function loadTripsFiltered() { throw new Error("reload failed"); }   // the reload at the end never happens
      async function loadMonthPlans() {}
    """, ["runGuarded", "generateMonth"], """
      await generateMonth();
      console.log(JSON.stringify({ shown: plansCache[0].private_km_enabled, all: allPlansCache[0].private_km_enabled, other: allPlansCache[1].private_km_enabled }));
    """)
    assert out == {"shown": True, "all": True, "other": False}


# ---- D1 an unknown-distance customer must not wipe a valid estimate ----

@needs_node
def test_estimate_survives_a_plan_change_while_an_unknown_distance_customer_is_selected():
    out = run_node(PLAN_CHANGE_STUBS + "let dropCustomerOverride = false;", PLAN_CHANGE_FUNCS, """
      dropCustomer = false;
      t_mid.value = '1'; pick(3);                                       // distance 0: no basis
      tripFormAuto.oneWayKm = 12; tripFormAuto.source = 'estimate'; recomputeTripKm();   // the user pressed the estimate button
      t_mid.value = '2'; onTripPlanChange();                            // the customer is still in the new catalog
      console.log(JSON.stringify({ dist: t_dist.value, src: t_dist_source.textContent, source: tripFormAuto.source }));
    """)
    assert out == {"dist": "24.0", "src": "odhad vzdialenosti", "source": "estimate"}


@needs_node
def test_unknown_distance_customer_still_clears_a_catalog_basis():
    out = _src("pick(1); pick(3);")
    assert out == {"src": "", "dist": ""}


# ---- D2 one helper drops the estimate wherever the destination changes by code ----

@needs_node
def test_picking_a_customer_while_a_request_runs_ignores_the_late_answer_and_leaves_no_computing_text():
    out = _est(LATE_SETUP + """
      pick(1);                                    // sets the destination from the customer
      release({ one_way_km: 12.3 }); await pending;
      console.log(JSON.stringify({ km: t_dist.value, src: t_dist_source.textContent, msg: t_estimate_msg.textContent, end: t_end.value }));
    """)
    assert out == {"km": "20.0", "src": "z číselníka zákazníkov", "msg": "", "end": "Alpha Street 1"}


@needs_node
def test_picking_a_customer_replaces_an_applied_estimate():
    out = _est("""
      t_mid.value = "1"; t_end.value = "Place A"; t_start.value = "Base Street 1, Testville";
      estimateBehaviour = () => ({ one_way_km: 12.3 });
      await estimateTripDistance();
      pick(3);                                    // unknown distance: the old estimate was for another destination
      console.log(JSON.stringify({ km: t_dist.value, src: t_dist_source.textContent, msg: t_estimate_msg.textContent }));
    """)
    assert out == {"km": "", "src": "", "msg": ""}


@needs_node
def test_plan_change_that_clears_the_destination_drops_the_estimate_too():
    out = run_node(PLAN_CHANGE_STUBS, PLAN_CHANGE_FUNCS, """
      t_mid.value = '1'; pick(1);
      tripFormAuto.oneWayKm = 12; tripFormAuto.source = 'estimate'; tripFormAuto.km = null; t_dist.value = ''; recomputeTripKm();
      t_estimate_msg.textContent = 'Odhad pre cieľ';
      t_mid.value = '2'; onTripPlanChange();     // customer dropped, destination cleared (C4)
      console.log(JSON.stringify({ end: t_end.value, dist: t_dist.value, src: t_dist_source.textContent, msg: t_estimate_msg.textContent, seq: tripEstimateSeq }));
    """)
    assert out["end"] == "" and out["dist"] == "" and out["src"] == "" and out["msg"] == "" and out["seq"] >= 1


@needs_node
def test_typing_a_destination_still_drops_an_automatic_estimate_but_keeps_a_typed_km():
    out = _est("""
      t_mid.value = "1"; t_end.value = "Place A"; t_start.value = "Base Street 1, Testville";
      estimateBehaviour = () => ({ one_way_km: 12.3 });
      await estimateTripDistance();
      t_end.value = "Place B"; onTripEndTyped();
      const a = { km: t_dist.value, src: t_dist_source.textContent, msg: t_estimate_msg.textContent };
      await estimateTripDistance(); userTypes("44"); t_end.value = "Place C"; onTripEndTyped();
      console.log(JSON.stringify({ a, b: { km: t_dist.value, src: t_dist_source.textContent } }));
    """)
    assert out == {"a": {"km": "", "src": "", "msg": ""}, "b": {"km": "44", "src": "zadané ručne"}}


# ---- D3 the start address belongs to the estimate too ----

@needs_node
def test_late_estimate_after_the_start_address_changed_is_ignored_and_leaves_no_computing_text():
    out = _est(LATE_SETUP + """
      t_start.value = "Other Base 2, Testville";   // e.g. a plan change re-prefilled the start
      release({ one_way_km: 12.3 }); await pending;
    """ + LATE_REPORT)
    assert out["km"] == "" and out["src"] == "" and out["msg"] == "" and out["btn"] is False


@needs_node
def test_late_estimate_is_applied_when_start_and_destination_are_unchanged():
    out = _est(LATE_SETUP + "t_start.value = '  Base Street 1, Testville '; release({ one_way_km: 12.3 }); await pending;" + LATE_REPORT)
    assert out["km"] == "24.6"
