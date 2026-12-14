"""Correction round 1 for the Mesačný sprievodca: logic cut out of app/static/index.html and run under node. NOT run in a browser."""
import json

from ui_helpers import needs_node, run_node

pytestmark = needs_node


def test_a_tick_survives_a_refresh_and_the_options_follow_a_changed_plan():
    out = run_node("""
function mkEl(v = "") { return { value: v, checked: false }; }
const x_mid = mkEl(), x_private_km = mkEl();
let allPlansCache = [{ id: 1, private_km_enabled: false }, { id: 2, private_km_enabled: true }];
let generateOptionsPlan = null;
""", ["syncGenerateOptionsFromPlan"], """
      x_mid.value = "1"; syncGenerateOptionsFromPlan();
      const initial = x_private_km.checked;
      x_private_km.checked = true;                       // the user ticks
      syncGenerateOptionsFromPlan(); syncGenerateOptionsFromPlan();   // refreshes render again
      const afterRefresh = x_private_km.checked;
      x_mid.value = "2"; syncGenerateOptionsFromPlan();  // another plan: its own value
      const plan2 = x_private_km.checked;
      x_mid.value = "1"; syncGenerateOptionsFromPlan();
      console.log(JSON.stringify({ initial, afterRefresh, plan2, back: x_private_km.checked }));
    """)
    assert out == {"initial": False, "afterRefresh": True, "plan2": True, "back": False}


SYNC_STUBS = """
function mkEl(v = "") { return { value: v, checked: false, hidden: false, innerHTML: "", textContent: "", options: [] }; }
const today_line = mkEl(); const ctx_vehicle = mkEl(), ctx_month = mkEl(), ctx_year = mkEl(), ctx_plan = mkEl(), ctx_plan_wrap = mkEl(), ctx_state = mkEl();
const x_mid = mkEl(), t_mid = mkEl(), list_mid_refuels = mkEl();
let vehiclesCache = [], allPlansCache = [], driversCache = [{ id: 1 }];
const MONTH_NAMES = ["január","február","marec","apríl","máj","jún","júl","august","september","október","november","december"];
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let guideSyncing = false, guideReady = false, guideMirroredPlan, activeModalId = null;
const stored = {}; let storedBeforeReady = null;
function storageSet(k, v) { stored[k] = v; return true; }
function storageGetJson(k, f) { return k in stored ? JSON.parse(stored[k]) : f; }
function syncGenerateOptionsFromPlan() {} function onTripPlanChange() {} function scheduleMonthRefresh() {}
function esc(v) { return String(v); }
function initTheme() {} function refreshTripColumnSelector() {} async function loadMeta() {} async function loadSettings() {}
async function loadCustomers() {} async function loadVehicleConsumptionSummary() {} async function loadHolidays() {} async function loadTripsFiltered() {}
function show() {}
// every loader ends the way syncSelectors does: it syncs the context with what has arrived so far
async function loadVehicles() { vehiclesCache = [{ id: 1, plate_number: "A", model: "M" }, { id: 2, plate_number: "B", model: "M" }]; syncGuideContext(); }
async function loadMonthPlans() {
  await Promise.resolve();
  storedBeforeReady = JSON.stringify(stored);
  allPlansCache = [{ id: 10, vehicle_id: 2, year: 2026, month: 5, driver_name: "X" }, { id: 11, vehicle_id: 2, year: 2026, month: 4, driver_name: "X" }];
  syncGuideContext();
}
async function loadDrivers() { driversCache = [{ id: 1 }]; syncGuideContext(); }
"""
CTX_FUNCS = ["resolveContextPlan", "pickInitialContext", "contextStateHtml", "renderToday", "syncGuideContext", "bootstrap"]


def test_first_visit_lands_on_the_latest_plan_and_nothing_is_stored_before_the_boot_ends():
    out = run_node(SYNC_STUBS, CTX_FUNCS, """
      await bootstrap();
      console.log(JSON.stringify({ ctx: { v: guideCtx.vehicleId, y: guideCtx.year, m: guideCtx.month, p: guideCtx.planId },
        storedBeforeReady, stored, ready: guideReady }));
    """)
    assert out["storedBeforeReady"] == "{}"
    assert out["ctx"] == {"v": 2, "y": 2026, "m": 5, "p": 10}
    assert json.loads(out["stored"]["guideContext"]) == {"vehicleId": 2, "year": 2026, "month": 5}
    assert out["ready"] is True


def test_a_failed_loader_does_not_block_the_start_context():
    out = run_node(SYNC_STUBS.replace("async function loadDrivers() {", "async function loadDrivers() { throw new Error('x');"), CTX_FUNCS, """
      await bootstrap();
      console.log(JSON.stringify({ ready: guideReady, v: guideCtx.vehicleId }));
    """)
    assert out["ready"] is True and out["v"] is not None
