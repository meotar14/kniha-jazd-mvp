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
const today_line = mkEl(); const ctx_vehicle = mkEl(), ctx_month = mkEl(), ctx_year = mkEl(), ctx_plan = mkEl(), ctx_plan_wrap = mkEl(), ctx_state = mkEl();
const x_mid = mkEl(), t_mid = mkEl(), list_mid_refuels = mkEl();
let vehiclesCache = [{ id: 1, plate_number: "AA111AA", model: "M1" }, { id: 2, plate_number: "BB222BB", model: "M2" }, { id: 3, plate_number: "CC333CC", model: "M3" }];
let driversCache = [{ id: 1 }];
let allPlansCache = PLANS;
const MONTH_NAMES = ["január","február","marec","apríl","máj","jún","júl","august","september","október","november","december"];
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let guideSyncing = false;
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
              "onContextPlanChange", "renderToday", "shiftContextMonth", "focusContextOnPlan", "syncGuideContext"]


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
