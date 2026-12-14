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
