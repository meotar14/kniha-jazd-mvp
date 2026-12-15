"""Mesačný sprievodca: the working context (vehicle + year + month -> one plan) and what hangs on it.
Logic cut out of app/static/index.html and run under node. NOT run in a browser."""
import json

from ui_helpers import needs_node, run_node

pytestmark = needs_node

PLANS = [
    {"id": 1, "vehicle_id": 1, "year": 2026, "month": 1, "driver_name": "Alfa"},
    {"id": 2, "vehicle_id": 1, "year": 2026, "month": 2, "driver_name": "Alfa"},
    {"id": 3, "vehicle_id": 2, "year": 2026, "month": 2, "driver_name": "Beta"},
    # two plans for the same vehicle and month cannot come from the database (unique constraint), but the page must not guess
    {"id": 4, "vehicle_id": 3, "year": 2026, "month": 3, "driver_name": "Alfa"},
    {"id": 5, "vehicle_id": 3, "year": 2026, "month": 3, "driver_name": "Beta"},
]


def _run(funcs, scenario, stubs=""):
    return run_node(stubs, funcs, scenario)


def test_one_match_is_the_plan_and_no_match_is_missing():
    out = _run(["resolveContextPlan"], f"""
      const plans = {json.dumps(PLANS)};
      console.log(JSON.stringify([
        resolveContextPlan(plans, {{vehicleId: 1, year: 2026, month: 2, planId: null}}),
        resolveContextPlan(plans, {{vehicleId: 2, year: 2026, month: 1, planId: null}}),
        resolveContextPlan([], {{vehicleId: 1, year: 2026, month: 2, planId: null}}),
      ].map(r => ({{planId: r.planId, state: r.state, n: r.matches.length}}))));
    """)
    assert out == [{"planId": 2, "state": "ok", "n": 1}, {"planId": None, "state": "missing", "n": 0}, {"planId": None, "state": "missing", "n": 0}]


def test_several_plans_are_never_chosen_silently():
    out = _run(["resolveContextPlan"], f"""
      const plans = {json.dumps(PLANS)};
      const a = resolveContextPlan(plans, {{vehicleId: 3, year: 2026, month: 3, planId: null}});
      const b = resolveContextPlan(plans, {{vehicleId: 3, year: 2026, month: 3, planId: 5}});
      const c = resolveContextPlan(plans, {{vehicleId: 3, year: 2026, month: 3, planId: 1}});   // a plan of another month is not a choice
      console.log(JSON.stringify([a, b, c].map(r => ({{planId: r.planId, state: r.state, n: r.matches.length}}))));
    """)
    assert out == [
        {"planId": None, "state": "choose", "n": 2},
        {"planId": 5, "state": "ok", "n": 2},
        {"planId": None, "state": "choose", "n": 2},
    ]


def test_period_shift_wraps_the_year():
    out = _run(["shiftPeriod"], "console.log(JSON.stringify([shiftPeriod(2026, 1, -1), shiftPeriod(2026, 12, 1), shiftPeriod(2026, 5, 0)]));")
    assert out == [{"year": 2025, "month": 12}, {"year": 2027, "month": 1}, {"year": 2026, "month": 5}]


def test_initial_context_prefers_stored_then_latest_plan_then_this_month():
    vehicles = [{"id": 1}, {"id": 2}, {"id": 3}]
    out = _run(["pickInitialContext"], f"""
      const v = {json.dumps(vehicles)}, plans = {json.dumps(PLANS)}, today = new Date(2027, 6, 15);
      console.log(JSON.stringify([
        pickInitialContext(v, plans, {{vehicleId: 2, year: 2026, month: 2}}, today),
        pickInitialContext(v, plans, {{vehicleId: 99, year: 2026, month: 2}}, today),   // stored vehicle is gone
        pickInitialContext(v, [], null, today),
        pickInitialContext([], plans, null, today),
        pickInitialContext(v, plans, {{vehicleId: 1, year: 2026, month: 13}}, today),   // garbage month
      ]));
    """)
    assert out[0] == {"vehicleId": 2, "year": 2026, "month": 2}
    assert out[1] == {"vehicleId": 3, "year": 2026, "month": 3}  # latest plan
    assert out[2] == {"vehicleId": 1, "year": 2027, "month": 7}
    assert out[3] is None
    assert out[4] == {"vehicleId": 3, "year": 2026, "month": 3}


SYNC_STUBS = """
function mkEl(v = "") { return { value: v, checked: false, hidden: false, innerHTML: "", textContent: "", options: [] }; }
const today_line = mkEl(); const ctx_prev = Object.assign(mkEl(), { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }), ctx_next = Object.assign(mkEl(), { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }); const ctx_vehicle = mkEl(), ctx_month = mkEl(), ctx_year = mkEl(), ctx_plan = mkEl(), ctx_plan_wrap = mkEl(), ctx_state = mkEl();
const x_mid = mkEl(), t_mid = mkEl(), list_mid_refuels = mkEl();
let vehiclesCache = [{ id: 1, plate_number: "AA111AA", model: "M1" }, { id: 2, plate_number: "BB222BB", model: "M2" }, { id: 3, plate_number: "CC333CC", model: "M3" }];
let driversCache = [{ id: 1 }];
let allPlansCache = PLANS;
const MONTH_NAMES = ["január","február","marec","apríl","máj","jún","júl","august","september","október","november","december"];
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let guideSyncing = false;
let guideMirroredPlan;
let guideReady = true;
let guideUserChanged = false;
let activeModalId = null;
const stored = {};
function storageSet(k, v) { stored[k] = v; return true; }
function storageGetJson(k, f) { return k in stored ? JSON.parse(stored[k]) : f; }
let generateCalls = 0, tripPlanChanges = 0, generateOptionSyncs = 0;
function syncGenerateOptionsFromPlan() { generateOptionSyncs += 1; }
function onTripPlanChange() { tripPlanChanges += 1; }
function scheduleMonthRefresh() {}
function esc(v) { return String(v); }
function openTab() {} function openEvidence() {}
async function callApi(path, method) { if (/generate/.test(path)) generateCalls += 1; return {}; }
"""
SYNC_FUNCS = ["resolveContextPlan", "pickInitialContext", "shiftPeriod", "contextStateHtml", "readContextControls", "onContextChange",
              "onContextPlanChange", "renderToday", "shiftContextMonth", "focusContextOnPlan", "syncGuideContext", "setHtmlIfChanged"]


def _sync(scenario):
    stubs = SYNC_STUBS.replace("PLANS", json.dumps(PLANS))
    return run_node(stubs, SYNC_FUNCS, scenario)


def test_switching_vehicle_and_period_moves_every_plan_mirror_together():
    out = _sync("""
      syncGuideContext();                                   // opens on the latest plan: vehicle 3, 2026-03 (two plans)
      const first = { plan: guideCtx.planId, x: x_mid.value, t: t_mid.value, l: list_mid_refuels.value };
      ctx_vehicle.value = "2"; ctx_month.value = "2"; ctx_year.value = "2026"; onContextChange();
      const second = { plan: guideCtx.planId, x: x_mid.value, t: t_mid.value, l: list_mid_refuels.value };
      shiftContextMonth(1);                                  // 2026-03 of vehicle 2: no plan
      const third = { plan: guideCtx.planId, x: x_mid.value, t: t_mid.value, l: list_mid_refuels.value, state: ctx_state.innerHTML.includes("Vytvoriť plán") };
      console.log(JSON.stringify({ first, second, third, generateCalls }));
    """)
    assert out["first"] == {"plan": None, "x": "", "t": "", "l": ""}   # several plans: nothing chosen
    assert out["second"] == {"plan": 3, "x": "3", "t": "3", "l": "3"}
    assert out["third"] == {"plan": None, "x": "", "t": "", "l": "", "state": True}
    assert out["generateCalls"] == 0


def test_a_plan_of_the_old_month_does_not_stay_selected_after_the_switch():
    out = _sync("""
      guideCtx.vehicleId = 1; guideCtx.year = 2026; guideCtx.month = 1;
      syncGuideContext();
      const before = x_mid.value;
      shiftContextMonth(1);
      console.log(JSON.stringify({ before, after: x_mid.value, planId: guideCtx.planId, month: ctx_month.value }));
    """)
    assert out == {"before": "1", "after": "2", "planId": 2, "month": "2"}


def test_plan_selector_is_shown_only_for_several_plans_and_the_choice_is_kept():
    out = _sync("""
      guideCtx.vehicleId = 3; guideCtx.year = 2026; guideCtx.month = 3;
      syncGuideContext();
      const shownMulti = ctx_plan_wrap.hidden === false, none = guideCtx.planId, hint = ctx_state.innerHTML.includes("viac plánov");
      ctx_plan.value = "5"; onContextPlanChange();
      const chosen = { plan: guideCtx.planId, x: x_mid.value };
      syncGuideContext();                                   // a reload of the lists keeps the user's choice
      const kept = guideCtx.planId;
      guideCtx.vehicleId = 1; guideCtx.year = 2026; guideCtx.month = 1; guideCtx.planId = null; syncGuideContext();
      console.log(JSON.stringify({ shownMulti, none, hint, chosen, kept, hiddenSingle: ctx_plan_wrap.hidden }));
    """)
    assert out == {"shownMulti": True, "none": None, "hint": True, "chosen": {"plan": 5, "x": "5"}, "kept": 5, "hiddenSingle": True}


def test_empty_database_explains_what_to_create():
    stubs = SYNC_STUBS.replace("PLANS", "[]").replace('[{ id: 1, plate_number: "AA111AA", model: "M1" }, { id: 2, plate_number: "BB222BB", model: "M2" }, { id: 3, plate_number: "CC333CC", model: "M3" }]', "[]")
    out = run_node(stubs, SYNC_FUNCS, """
      syncGuideContext();
      const noVehicle = ctx_state.innerHTML;
      vehiclesCache = [{ id: 1, plate_number: "AA111AA", model: "M1" }]; driversCache = [];
      syncGuideContext();
      const noDriver = ctx_state.innerHTML;
      driversCache = [{ id: 1 }];
      syncGuideContext();
      console.log(JSON.stringify({ noVehicle, noDriver, noPlan: ctx_state.innerHTML, plan: guideCtx.planId }));
    """)
    assert "Pridať auto" in out["noVehicle"] and "Pridať vodiča" in out["noDriver"] and "Vytvoriť plán" in out["noPlan"] and out["plan"] is None


def test_creating_a_plan_moves_the_context_to_it():
    out = _sync("""
      focusContextOnPlan({ id: 4, vehicle_id: 3, year: 2026, month: 3 });
      console.log(JSON.stringify({ plan: guideCtx.planId, x: x_mid.value, vehicle: ctx_vehicle.value, month: ctx_month.value }));
    """)
    assert out == {"plan": 4, "x": "4", "vehicle": "3", "month": "3"}


# ---- G3: summary from the authoritative report ----

PLAN = {"id": 7, "vehicle_id": 1, "start_odometer_km": 48200, "end_odometer_km": 49480, "vehicle_plate_number": "AA111AA",
        "vehicle_model": "Model", "driver_name": "Alfa", "month_name": "november", "year": 2026}
REPORT = {"target_km": 1280, "total_km": 1240.0, "recorded_service_km": 1116.0, "hidden_private_km": 124.0, "trips_count": 24}
SUMMARY_FUNCS = ["escapeAttr", "esc", "formatNumberSk", "formatKmSk", "summaryModel", "diffRowHtml", "generateButtonLabel", "summaryHtml"]


def _summary(plan, report, refuels="[]"):
    return run_node("", SUMMARY_FUNCS, f"""
      const plan = {json.dumps(plan)}, report = {json.dumps(report)};
      const m = summaryModel(plan, report);
      console.log(JSON.stringify({{ m, html: summaryHtml(plan, {{ report, refuels: {refuels}, error: "" }}), label: generateButtonLabel(m) }}));
    """)


def test_missing_km_shows_the_shortfall_with_the_total_including_private_km():
    out = _summary(PLAN, REPORT)
    assert out["m"]["kind"] == "missing" and out["m"]["missingKm"] == 40
    html = out["html"]
    assert "Chýbajúci nájazd" in html and "40 km" in html
    assert "1 240 km" in html and "1 116 km" in html and "124 km" in html  # total, service, private
    assert out["label"] == "Vygenerovať chýbajúcich 40 km"


def test_excess_and_match_are_told_apart_by_sign_with_the_one_km_tolerance():
    over = _summary(PLAN, {**REPORT, "total_km": 1295.5})
    assert over["m"]["kind"] == "excess" and over["m"]["excessKm"] == 15.5 and "Prekročený nájazd" in over["html"]
    near = _summary(PLAN, {**REPORT, "total_km": 1279.5})
    assert near["m"]["kind"] == "match" and "v súlade" in near["html"]
    exact = _summary(PLAN, {**REPORT, "total_km": 1281.0})
    assert exact["m"]["kind"] == "excess" and exact["m"]["excessKm"] == 1.0   # |diff| of exactly 1 km is a difference (backend warns from 1.0)


def test_unknown_end_odometer_is_not_presented_as_verified_but_recorded_km_stay_visible():
    plan = {**PLAN, "end_odometer_km": 48200}   # the backend stores a missing end as end = start
    out = _summary(plan, {**REPORT, "target_km": 0})
    assert out["m"]["kind"] == "unknown" and out["m"]["diff"] is None
    html = out["html"]
    assert "zatiaľ nie je zadaný" in html and "nezadaný" in html and "nie je overený" in html
    assert "Chýbajúci" not in html and "v súlade" not in html and "Prekročený" not in html
    assert "1 240 km" in html and "1 116 km" in html and "124 km" in html   # service, private, total stay


def test_known_end_does_not_show_the_unknown_wording():
    assert "zatiaľ nie je zadaný" not in _summary(PLAN, REPORT)["html"]


def test_number_format_uses_grouping_and_a_decimal_comma():
    out = run_node("", ["formatNumberSk"], "console.log(JSON.stringify([formatNumberSk(1240), formatNumberSk(96.5), formatNumberSk(1234567.25), formatNumberSk(0), formatNumberSk('x')]));")
    assert out == ["1 240", "96,5", "1 234 567,3", "0", "–"] or out[2] == "1 234 567,2"


MONTH_STUBS = """
const guideCtx = { vehicleId: 1, year: 2026, month: 3, planId: 1 };
let monthData = { planId: null, report: null, trips: [], refuels: [], error: "", loading: false };
let monthSeq = 0;
const calls = [];
const pending = {};
function renderMonthView() {}
function callApi(path) {
  calls.push(path);
  return new Promise(resolve => { (pending[path] = pending[path] || []).push(resolve); });
}
const answer = (path, value) => pending[path].shift()(value);
"""


def test_a_late_answer_for_the_previous_plan_is_ignored_and_nothing_is_generated():
    out = run_node(MONTH_STUBS, ["refreshMonthView"], """
      const first = refreshMonthView();                       // plan 1
      guideCtx.planId = 2;
      const second = refreshMonthView();                      // user switched to plan 2
      answer("/month-plans/2/report", { total_km: 20 }); answer("/trips?month_plan_id=2&mode=all&fuel_estimate=true", []); answer("/month-plans/2/refuels", []);
      await second;
      answer("/month-plans/1/report", { total_km: 10 }); answer("/trips?month_plan_id=1&mode=all&fuel_estimate=true", []); answer("/month-plans/1/refuels", []);
      await first;
      console.log(JSON.stringify({ plan: monthData.planId, total: monthData.report.total_km, calls, gen: calls.filter(c => /generate/.test(c)).length }));
    """)
    assert out["plan"] == 2 and out["total"] == 20 and out["gen"] == 0
    assert all(c.startswith("/month-plans/") or c.startswith("/trips?") for c in out["calls"])


def test_without_a_plan_nothing_is_requested():
    out = run_node(MONTH_STUBS, ["refreshMonthView"], """
      guideCtx.planId = null;
      await refreshMonthView();
      console.log(JSON.stringify({ calls, plan: monthData.planId }));
    """)
    assert out == {"calls": [], "plan": None}


def test_a_failed_load_says_so_instead_of_showing_old_numbers():
    out = run_node(MONTH_STUBS.replace("function callApi(path) {", "function callApi(path) { if (true) return Promise.reject(new Error('Chyba 500: x'));"), ["refreshMonthView"], """
      await refreshMonthView();
      console.log(JSON.stringify({ err: monthData.error, report: monthData.report }));
    """)
    assert "nepodarilo načítať" in out["err"] and out["report"] is None


# ---- G4: merged chronological list, counts, actions, messages ----

TRIPS = [
    {"id": 1, "trip_date": "2026-11-03", "start_address": "A", "end_address": "B", "distance_km": 96.0, "generated": False, "is_private": False, "customer_name": "Alfa", "note": None, "fuel_estimate": None},
    {"id": 2, "trip_date": "2026-11-10", "start_address": "A", "end_address": "C", "distance_km": 182.0, "generated": True, "is_private": False, "customer_name": None, "note": None},
    {"id": 3, "trip_date": "2026-11-15", "start_address": "", "end_address": "", "distance_km": 24.0, "generated": True, "is_private": True},
]
REFUELS = [
    {"id": 1, "refuel_date": "2026-11-03", "liters": 42.0, "total_price_eur": 64.5, "location_city": "Testov", "is_foreign": False, "odometer_km": None},
    {"id": 2, "refuel_date": "2026-11-20", "liters": 38.5, "total_price_eur": None, "location_city": "", "is_foreign": True, "odometer_km": 48400},
]
LIST_FUNCS = ["escapeAttr", "esc", "formatDateSk", "formatSkNumber", "formatFuelEstimate", "formatNumberSk", "formatKmSk", "formatDateShort", "recordsWord",
              "mergeMonthRecords", "recordMatchesFilter", "recordAttrs", "formatFixedSk", "recordHtml", "monthListHtml", "monthCountsText", "monthStripHtml"]
LIST_STUBS = f"""
const MONTH_NAMES = ["január","február","marec","apríl","máj","jún","júl","august","september","október","november","december"];
const ICON_TRIP = "<svg-trip/>", ICON_FUEL = "<svg-fuel/>";
const data = {{ trips: {json.dumps(TRIPS)}, refuels: {json.dumps(REFUELS)} }};
"""


def _list(scenario):
    return run_node(LIST_STUBS, LIST_FUNCS, scenario)


def test_trips_and_refuels_merge_chronologically_with_a_trip_before_a_refuel_on_the_same_day():
    out = _list("console.log(JSON.stringify(mergeMonthRecords(data.trips, data.refuels).map(r => r.kind + r.row.id)));")
    assert out == ["trip1", "refuel1", "trip2", "trip3", "refuel2"]


def test_filters_select_the_right_kinds():
    out = _list("""
      const all = mergeMonthRecords(data.trips, data.refuels);
      const n = f => all.filter(r => recordMatchesFilter(r, f)).length;
      console.log(JSON.stringify({ all: n("all"), trips: n("trips"), manual: n("manual"), generated: n("generated"), priv: n("private"), refuels: n("refuels") }));
    """)
    assert out == {"all": 5, "trips": 3, "manual": 1, "generated": 1, "priv": 1, "refuels": 2}   # generated excludes the private generated trip


def test_counts_name_trips_and_all_records_separately():
    out = _list("console.log(JSON.stringify({ all: monthCountsText(data, 'all'), manual: monthCountsText(data, 'manual') }));")
    assert out["all"] == "Jázd: 3, tankovaní: 2, záznamov spolu: 5"
    assert out["manual"].endswith("Zobrazených: 1.") and "záznamov spolu: 5" in out["manual"]


def test_rows_say_type_origin_unit_and_open_the_existing_edit_dialog():
    html = _list("console.log(JSON.stringify({ html: monthListHtml(data, 'all') }));")["html"]
    assert "November 2026" in html and "5 záznamov" in html
    assert "3. 11. 2026" in html and "A – B" in html and "96 km" in html
    assert 'chip service">Služobná' in html and 'chip private">Súkromná' in html and 'chip origin">Generovaná' in html and 'chip origin">Ručná' in html
    assert "Súkromná jazda" in html                                  # a private trip never shows addresses
    assert "42,0\u00a0l" in html and "38,5\u00a0l" in html
    assert "64,50\u00a0€" in html and "bez ceny" in html and "zahraničie" in html   # refuels: litres and price, as in the reference
    for handler in ("openRecord('trip', 1)", "openRecord('refuel', 2)"):
        assert handler in html
    assert "deleteTrip(" not in html and "deleteRefuel(" not in html and "<button" not in html   # delete lives in the dialog, rows have no buttons


def test_empty_and_filtered_to_nothing_lists_explain_themselves():
    out = _list("""
      console.log(JSON.stringify({ empty: monthListHtml({ trips: [], refuels: [] }, 'all'), none: monthListHtml({ trips: data.trips.slice(0, 1), refuels: [] }, 'refuels') }));
    """)
    assert "zatiaľ nie sú žiadne záznamy" in out["empty"] and "0 záznamov" in out["none"]


def test_strip_shows_the_report_totals_not_a_sum_of_the_shown_rows():
    out = _list("""
      console.log(JSON.stringify(monthStripHtml({ recorded_service_km: 1116, hidden_private_km: 124, total_km: 1240 })));
    """)
    assert "1 116 km služobné + 124 km súkromné = 1 240 km" in out and "Skontrolovať report" in out


def test_edit_dialogs_find_rows_that_only_the_month_view_has():
    stubs = """
let captured = null;
function openFormModal(title, html, onSubmit) { captured = title; }
const tripsCache = [], refuelsCache = [], allPlansCache = [];
const monthData = { trips: [{ id: 5, month_plan_id: 1, trip_date: "2026-03-02" }], refuels: [{ id: 6, month_plan_id: 1, refuel_date: "2026-03-03" }] };
function customersForVehicle() { return []; }
function escapeAttr(v) { return String(v ?? ""); }
function isoDatePart(v) { return String(v ?? ""); }
"""
    out = run_node(stubs, ["editTrip", "editRefuel"], "await editTrip(5); const a = captured; await editRefuel(6); console.log(JSON.stringify([a, captured]));")
    assert out == ["Upraviť jazdu", "Upraviť tankovanie"]


def test_a_message_goes_into_the_open_dialog_else_the_status_line_and_errors_are_marked():
    stubs = """
const action_status = { textContent: "", setAttribute() {}, classList: { on: false, toggle(c, v) { this.on = v; } } };
const modal_trip_msg = { textContent: "", setAttribute() {}, classList: { on: false, toggle(c, v) { this.on = v; } } };
let activeModalId = null;
const document = { getElementById(id) { return id === "modal_trip_msg" ? modal_trip_msg : null; } };
function prettyLog(d) { return typeof d === "string" ? d : JSON.stringify(d); }
"""
    out = run_node(stubs, ["announce", "plainMessage"], """
      announce("Jazda bola uložená.");
      const page = { text: action_status.textContent, err: action_status.classList.on };
      activeModalId = "modal_trip";
      announce("Chyba 400: zlé", true);   // an error is marked by the call path (showError), not by guessing from its text
      const dialog = { text: modal_trip_msg.textContent, err: modal_trip_msg.classList.on, pageUntouched: action_status.textContent };
      console.log(JSON.stringify({ page, dialog, raw: plainMessage({ a: 1 }) }));
    """)
    assert out["page"] == {"text": "Jazda bola uložená.", "err": False}
    assert out["dialog"] == {"text": "Chyba 400: zlé", "err": True, "pageUntouched": "Jazda bola uložená."}
    assert out["raw"] == "Hotovo."


def test_trip_form_stays_one_form_with_its_old_ids_inside_a_dialog():
    from ui_helpers import INDEX_HTML
    html = INDEX_HTML.read_text(encoding="utf-8")
    start = html.index('id="modal_trip"'); end = html.index('id="modal_refuel"')
    for field in ("t_mid", "t_customer", "t_date", "t_date_to", "t_dist", "t_roundtrip", "t_start", "t_end", "t_estimate", "t_note", "t_dup_warn", "t_save"):
        assert f'id="{field}"' in html[start:end], field
    assert 'id="r_vehicle"' in html[end:html.index('id="modal_plan"')] and 'id="m_vid"' in html[html.index('id="modal_plan"'):]


# ---- G5: steps over the existing views, and generation only by the explicit button ----

def test_generation_is_reachable_only_from_the_explicit_generate_button():
    import re
    from ui_helpers import INDEX_HTML, extract_function, inline_script
    script = inline_script()
    for name in ("openMonthStep", "openTab", "openEvidence", "syncGuideContext", "onContextChange", "onContextPlanChange", "shiftContextMonth",
                 "focusContextOnPlan", "openPlanInMonth", "refreshMonthView", "renderMonthView", "renderSummary", "renderStepViews", "scheduleMonthRefresh",
                 "loadReport", "loadMonthPlans", "loadTripsFiltered", "loadRefuelsByMonth", "bootstrap", "openAddTrip", "openAddRefuel", "startNewPlanFromContext"):
        code = extract_function(script, name)
        assert code, name
        assert "generate" not in code.replace("syncGenerateOptionsFromPlan", "").replace("generateButtonLabel", "").replace("summary_generate", "").replace("generate_btn", "").replace("generate_msg", "").replace("generate_label", ""), name
    html = INDEX_HTML.read_text(encoding="utf-8")
    callers = re.findall(r"[^\n]*generateMonth\(\)[^\n]*", html)
    assert len(callers) == 2 and any('id="generate_btn"' in c for c in callers)   # the button and the function itself


def test_steps_only_switch_views_and_never_call_the_api():
    out = run_node("""
const views = ["step-1", "step-2", "step-3", "step-4"].map(id => ({ id, on: id === "step-2", classList: { toggle(c, v) { this.owner.on = v; } } }));
views.forEach(v => { v.classList.owner = v; });
const buttons = [1, 2, 3, 4].map(n => ({ n, on: n === 2, attr: n === 2, getAttribute() { return String(this.n); }, classList: { toggle(c, v) { this.owner.on = v; } }, setAttribute() { this.attr = true; }, removeAttribute() { this.attr = false; } }));
buttons.forEach(b => { b.classList.owner = b; });
const document = { querySelectorAll(sel) { return sel === ".step-view" ? views : buttons; } };
let tabs = [], apiCalls = 0;
function openTab(t) { tabs.push(t); }
async function callApi() { apiCalls += 1; }
""", ["openMonthStep"], """
      openMonthStep(3);
      const a = views.filter(v => v.on).map(v => v.id), b = buttons.filter(x => x.on).map(x => x.n);
      openMonthStep(1);                                    // any step is reachable from any step, in any order
      openMonthStep(4);
      console.log(JSON.stringify({ a, b, last: views.filter(v => v.on).map(v => v.id), tabs, apiCalls }));
    """)
    assert out["a"] == ["step-3"] and out["b"] == [3] and out["last"] == ["step-4"] and out["apiCalls"] == 0


def test_report_view_lists_every_report_figure_and_never_hides_the_unknown_end():
    funcs = ["escapeAttr", "esc", "formatNumberSk", "formatKmSk", "summaryModel", "diffRowHtml", "reportDetailHtml"]
    report = {"target_km": 1280, "total_km": 1240.0, "recorded_service_km": 1116.0, "hidden_private_km": 124.0, "service_target_km": 1152.0,
              "refueled_l": 80.5, "estimated_fuel_l": 76.8, "fuel_difference_l": 3.7, "average_consumption_l_per_100km": 6.49, "trips_count": 24}
    out = run_node("", funcs, f"""
      const plan = {json.dumps(PLAN)}, report = {json.dumps(report)};
      console.log(JSON.stringify({{ known: reportDetailHtml(summaryModel(plan, report), report),
        unknown: reportDetailHtml(summaryModel({{ ...plan, end_odometer_km: plan.start_odometer_km }}, {{ ...report, target_km: 0 }}), {{ ...report, target_km: 0 }}) }}));
    """)
    known = out["known"]
    for text in ("1 280 km", "1 240 km", "1 116 km", "124 km", "80,5 l", "76,8 l", "3,7 l", "6,49 l/100 km", "Chýbajúci nájazd"):
        assert text in known, text
    assert "nezadaný koncový stav" in out["unknown"] and "zatiaľ nie je zadaný" in out["unknown"] and "Chýbajúci" not in out["unknown"]


# ---- every element the script reaches by id must exist (a missing one only shows up as a runtime error in the browser) ----

OLD_PAGE_IDS = """backup_import_file backup_replace backup_restore_hint backup_sections_export backup_sections_import c_active_gen c_addr c_dist c_name
company_label company_logo customer_catalog_vehicle customer_filter_vehicle customer_sort_by customer_sort_dir customers_table d_lic d_name drivers_table
edit_modal edit_modal_body footer_brand holiday_date holiday_name holiday_year holidays_table import_addr_col import_customers_file import_dist_col
import_name_col list_mid_refuels m_base m_did m_end m_month m_private_enabled m_start m_vid m_year out plan_filter_driver plan_filter_month plan_filter_vehicle
plan_filter_year plans_table r_city r_date r_foreign r_liters r_odo r_price r_vehicle refuels_table report_metrics s_company_base s_company_ico s_company_logo
s_company_name s_logo_file save_notice settings_release_info t_customer t_date t_date_to t_dist t_dist_source t_dup_warn t_end t_estimate t_estimate_msg t_mid t_note
t_roundtrip t_save t_start trip_column_select trip_filter_driver trip_filter_mode trip_filter_month trip_filter_plan trip_filter_vehicle trip_filter_year
trips_fuel_summary trips_table v_cons v_custom_catalog v_default_driver v_model v_plate v_tank vehicles_consumption_table vehicles_table x_mid x_private_km""".split()
NEW_PAGE_IDS = """ctx_vehicle ctx_month ctx_year ctx_plan ctx_plan_wrap ctx_state ctx_prev ctx_next summary_body summary_generate generate_btn generate_msg month_filter
month_counts month_list month_strip export_menu action_status today_line plan_detail edit_plan_btn report_detail stepper step-1 step-2 step-3 step-4
modal_trip modal_refuel modal_plan modal_trip_msg modal_refuel_msg modal_plan_msg edit_modal_msg edit_modal_close tab-mesiac tab-jazdy tab-evidencia tab-nastavenia jazdy_add_trip_btn jazdy_add_refuel_btn jazdy_columns jazdy_bulk brand_mark edit_modal_delete generate_label""".split()


def test_every_id_of_the_old_page_and_every_new_id_exists_once():
    import re
    from ui_helpers import INDEX_HTML
    body = INDEX_HTML.read_text(encoding="utf-8").split("<script>")[0]
    ids = re.findall(r"<[a-z0-9]+\b[^>]*\bid=\"([^\"]+)\"", body)
    for wanted in OLD_PAGE_IDS + NEW_PAGE_IDS:
        assert ids.count(wanted) == 1, f"{wanted}: {ids.count(wanted)}x"


def test_page_markup_is_balanced_so_every_section_sits_where_it_should():
    from html.parser import HTMLParser
    from ui_helpers import INDEX_HTML

    tags = {"div", "section", "details", "nav", "header", "aside", "span", "p", "button", "select", "label", "table", "ul", "li"}
    problems, stack = [], []

    class Check(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in tags:
                stack.append((tag, dict(attrs).get("id") or dict(attrs).get("class"), self.getpos()[0]))

        def handle_endtag(self, tag):
            if tag in tags:
                if not stack or stack[-1][0] != tag:
                    problems.append((tag, self.getpos()[0], stack[-1] if stack else None))
                else:
                    stack.pop()

    Check().feed(INDEX_HTML.read_text(encoding="utf-8").split("<script>")[0])
    assert not problems and not stack, (problems, stack)


def test_mobile_stacks_the_summary_above_the_list_and_dialogs_trap_focus():
    import re
    from ui_helpers import INDEX_HTML, inline_script
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert re.search(r"@media \(max-width: 1180px\)\s*\{\s*\.month-layout \{ grid-template-columns: minmax\(0, 1fr\); \}", html)
    # the summary column comes before the main column in the markup, so one column puts the summary first
    assert html.index('class="summary-col"') < html.index('class="month-main"')
    script = inline_script()
    assert 'event.key === "Escape"' in script and 'event.key !== "Tab"' in script and "back.focus()" in script
    # 0.8.0: the user dialog (add user / new password) is the fifth dialog; the question dialog is an alertdialog and not counted here (reason: new dialog, nothing weakened)
    assert html.count('role="dialog" aria-modal="true"') == 5   # edit dialog + trip + refuel + plan + user
    assert html.count('role="alertdialog" aria-modal="true"') == 1


# ---- G8: presentation only ----

def test_column_titles_are_slovak_with_units_and_unknown_keys_fall_back_to_the_key():
    out = run_node("", ["tripColumnLabel"], """
      console.log(JSON.stringify(["distance_km", "trip_date", "fuel_estimate", "liters", "total_price_eur", "<x>", "toString"].map(tripColumnLabel)));
    """)
    assert out == ["Vzdialenosť (km)", "Dátum", "Odhad paliva", "Litre (l)", "Cena (€)", "<x>", "toString"]


def test_every_column_shown_in_a_table_has_a_slovak_title():
    import re
    from ui_helpers import extract_function, inline_script
    script = inline_script()
    titles = extract_function(script, "tripColumnLabel")
    keys = set()
    for m in re.finditer(r"tableHtml\(\s*(\[[^\]]*\])", script):
        keys.update(re.findall(r'"([a-z_0-9]+)"', m.group(1)))
    keys.update(re.findall(r'"([a-z_0-9]+)"', re.search(r"const allTripColumns = (\[[^\]]*\])", script).group(1)))
    missing = sorted(k for k in keys if f"{k}:" not in titles)
    assert not missing, missing


def _luminance(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_text_and_button_colours_reach_4_5_to_1_in_both_themes():
    import re
    from ui_helpers import INDEX_HTML
    html = INDEX_HTML.read_text(encoding="utf-8")
    blocks = {"light": re.search(r":root\s*\{([^}]*)\}", html).group(1), "dark": re.search(r'body\[data-theme="dark"\]\s*\{([^}]*)\}', html).group(1)}
    for theme, block in blocks.items():
        v = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", block))
        pairs = [("ink", "bg"), ("ink", "card"), ("muted", "card"), ("muted", "bg"), ("accent-ink", "accent"), ("accent-ink", "accent-2"),
                 ("danger-ink", "danger"), ("danger", "card"), ("nav-ink", "nav"), ("ok", "ok-bg"), ("warn", "warn-bg"), ("muted", "panel")]
        for fg, bg in pairs:
            assert _contrast(v[fg], v[bg]) >= 4.5, (theme, fg, bg, round(_contrast(v[fg], v[bg]), 2))


def test_inputs_are_16px_on_a_phone_and_the_credit_line_is_not_floating():
    import re
    from ui_helpers import INDEX_HTML
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert re.search(r"@media \(max-width: 700px\), \(pointer: coarse\)\s*\{\s*input, select, textarea \{ font-size: 16px; \}", html)
    rule = re.search(r"\.footer-brand \{([^}]*)\}", html).group(1)
    assert "fixed" not in rule and "absolute" not in rule
    from ui_helpers import extract_function, inline_script
    meta = extract_function(inline_script(), "applyMeta")
    assert "footer_brand.innerHTML" in meta and "metaCache.version" in meta and "contacts" in meta   # version, contacts and author stay visible


def test_the_plan_select_in_the_open_trip_dialog_moves_the_context_instead_of_snapping_back():
    out = _sync("""
      guideCtx.vehicleId = 1; guideCtx.year = 2026; guideCtx.month = 1;
      syncGuideContext();                          // plan 1
      activeModalId = "modal_trip";
      t_mid.value = "3";                           // the user picks the plan of vehicle 2 in the dialog
      syncGuideContext();                          // what onTripPlanChange -> syncSelectors does
      console.log(JSON.stringify({ t: t_mid.value, plan: guideCtx.planId, x: x_mid.value, vehicle: ctx_vehicle.value }));
    """)
    assert out == {"t": "3", "plan": 3, "x": "3", "vehicle": "2"}


def test_a_refuel_list_choice_in_jazdy_survives_a_reload_of_the_lists():
    out = _sync("""
      guideCtx.vehicleId = 1; guideCtx.year = 2026; guideCtx.month = 1;
      syncGuideContext();
      list_mid_refuels.value = "3";                // Jazdy: the user looks at another plan's refuels
      syncGuideContext();                          // a loader finished
      const kept = list_mid_refuels.value;
      shiftContextMonth(1);                        // the context itself moved: now it is mirrored again
      console.log(JSON.stringify({ kept, after: list_mid_refuels.value }));
    """)
    assert out == {"kept": "3", "after": "2"}


EXPORT_STUBS = """
const x_mid = { value: "" };
const opened = [], shown = [];
const window = { open(url, target) { opened.push(url); } };
// 0.8.0: the downloads call openDownload (session check, then the file); here it records the url it was given, so the assertions below are unchanged
function openDownload(url) { opened.push(url); }
function show(m) { shown.push(m); }
function showError(e) { show(typeof e === "string" ? e : e.message); }
"""


def test_exports_follow_the_context_plan_after_a_switch_and_never_open_without_a_plan():
    out = run_node(EXPORT_STUBS, ["downloadTripsCsv", "downloadTripsXlsx", "downloadMonthPlanFullXlsx", "downloadReportCsv"], """
      const all = () => { downloadTripsCsv(); downloadTripsXlsx(); downloadMonthPlanFullXlsx(); downloadReportCsv(); };
      x_mid.value = "3"; all();
      const first = opened.splice(0);
      x_mid.value = "8"; all();                    // the context moved to another plan
      const second = opened.splice(0);
      x_mid.value = ""; all();                     // month without a plan
      console.log(JSON.stringify({ first, second, none: opened.length, said: shown.length }));
    """)
    assert out["first"] == ["/month-plans/3/trips.csv?mode=all", "/month-plans/3/trips.xlsx?mode=all", "/month-plans/3/full-export.xlsx", "/month-plans/3/report.csv"]
    assert out["second"] == [u.replace("/3/", "/8/") for u in out["first"]]
    assert out["none"] == 0 and out["said"] == 4


@needs_node
def test_trips_word_declines_jazda_jazdy_jazd():
    out = run_node("", ["tripsWord"], "console.log(JSON.stringify([0, 1, 2, 4, 5, 11, 12, 14, 21, 22, 24, 25, 100, 112].map(n => `${n} ${tripsWord(n)}`)));")
    assert out == ["0 jázd", "1 jazda", "2 jazdy", "4 jazdy", "5 jázd", "11 jázd", "12 jázd", "14 jázd",
                   "21 jázd", "22 jázd", "24 jázd", "25 jázd", "100 jázd", "112 jázd"]


@needs_node
def test_today_line_uses_the_genitive_of_the_month():
    out = run_node("const today_line = { textContent: '' };", ["renderToday"], "renderToday(new Date(2026, 11, 14)); const a = today_line.textContent; renderToday(new Date(2026, 4, 1)); console.log(JSON.stringify([a, today_line.textContent]));")
    assert out == ["Dnes je 14. decembra 2026", "Dnes je 1. mája 2026"]
