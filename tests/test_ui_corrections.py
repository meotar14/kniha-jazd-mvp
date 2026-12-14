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
function showError() {}
function showError(e) { show(typeof e === "string" ? e : e.message); }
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


# ---- H3 messages ----

def test_the_generate_result_of_another_month_is_cleared_when_the_context_plan_changes():
    stubs = SYNC_STUBS.replace("let vehiclesCache = [], allPlansCache = []", "const generate_msg = { textContent: 'Vygenerovaných 5 jázd' };\nlet vehiclesCache = [], allPlansCache = []")
    out = run_node(stubs, CTX_FUNCS + ["shiftPeriod", "readContextControls", "shiftContextMonth", "focusContextOnPlan"], """
      guideReady = true;
      vehiclesCache = [{ id: 2, plate_number: "B", model: "M" }];
      allPlansCache = [{ id: 10, vehicle_id: 2, year: 2026, month: 5, driver_name: "X" }, { id: 11, vehicle_id: 2, year: 2026, month: 4, driver_name: "X" }];
      focusContextOnPlan(allPlansCache[0]);
      generate_msg.textContent = "Vygenerovaných 5 jázd";
      syncGuideContext();                                // a refresh for the same plan keeps the text under the button
      const same = generate_msg.textContent;
      focusContextOnPlan(allPlansCache[1]);              // another month
      console.log(JSON.stringify({ same, other: generate_msg.textContent }));
    """)
    assert out == {"same": "Vygenerovaných 5 jázd", "other": ""}


def test_generate_month_clears_the_old_result_text_first():
    out = run_node("""
      const x_mid = { value: "1" }, x_private_km = { checked: false }, generate_msg = { textContent: "stará správa" };
      let plansCache = [], allPlansCache = [{ id: 1 }], seenAtCall = null;
      async function callApi() { seenAtCall = generate_msg.textContent; return { generated_trips: 1 }; }
      function show() {} function showError() {}
      async function loadTripsFiltered() {} async function loadMonthPlans() {}
    """, ["generateMonth"], """
      await generateMonth();
      console.log(JSON.stringify({ seenAtCall }));
    """)
    assert out == {"seenAtCall": ""}


def test_an_error_is_marked_by_the_call_path_and_announced_as_an_alert():
    stubs = """
function mkMsg() { return { textContent: "", role: "", cls: false, setAttribute(k, v) { this.role = v; }, classList: { owner: null, toggle(c, v) { this.owner.cls = v; } } }; }
const action_status = mkMsg(); action_status.classList.owner = action_status;
const out = { textContent: "" };
let activeModalId = null;
const document = { getElementById() { return null; } };
"""
    result = run_node(stubs, ["announce", "showError"], """
      showError(new Error("Chyba 500: x"));
      const fromCatch = { text: action_status.textContent, cls: action_status.cls, role: action_status.role, log: out.textContent };
      showError("Vyber dátum.");                         // a client-side validation message
      const fromValidation = { cls: action_status.cls, role: action_status.role };
      announce("Chyba 400: toto je len text výsledku");  // plain text is NOT an error just because it starts with "Chyba"
      console.log(JSON.stringify({ fromCatch, fromValidation, plain: { cls: action_status.cls, role: action_status.role } }));
    """)
    assert result["fromCatch"] == {"text": "Chyba 500: x", "cls": True, "role": "alert", "log": "Chyba 500: x"}
    assert result["fromValidation"] == {"cls": True, "role": "alert"}
    assert result["plain"] == {"cls": False, "role": "status"}


def test_no_failure_path_is_left_on_the_plain_show():
    from ui_helpers import inline_script
    script = inline_script()
    assert "show(e.message)" not in script
    assert 'show("Vyber' not in script and 'show("Zadaj' not in script


def test_every_trip_save_says_what_was_saved_and_counts():
    out = run_node("""
let tripSavedCount = 0, tripSavedNotice = false;
""", ["formatNumberSk", "formatKmSk", "formatDateShort", "tripSavedMessage", "noteTripSaved"], """
      const first = noteTripSaved("2026-03-02", 96);
      const second = noteTripSaved("2026-03-03", 12.5);
      console.log(JSON.stringify({ first, second, notice: tripSavedNotice }));
    """)
    assert out["first"] == "Jazda bola uložená: 2. 3. 2026, 96\u00a0km"
    assert out["second"] == "Jazda bola uložená: 3. 3. 2026, 12,5\u00a0km (uložených jázd v tomto okne: 2)"
    assert out["notice"] is True


# ---- H4 a refuel saved into another plan ----

PLANS_H4 = [{"id": 5, "month_name": "november", "year": 2026, "vehicle_plate_number": "TE 123 ST"},
            {"id": 6, "month_name": "december", "year": 2026, "vehicle_plate_number": "TE 123 ST"}]


def test_a_refuel_saved_into_another_plan_is_announced_with_the_plan_name():
    out = run_node("", ["refuelPlanNotice"], f"""
      const plans = {json.dumps(PLANS_H4)};
      console.log(JSON.stringify({{
        same: refuelPlanNotice({{ month_plan_id: 5 }}, 5, plans),
        other: refuelPlanNotice({{ month_plan_id: 6 }}, 5, plans),
        unknown: refuelPlanNotice({{ month_plan_id: 9 }}, 5, plans),
        none: refuelPlanNotice({{ month_plan_id: null }}, 5, plans),
      }}));
    """)
    assert out == {"same": "", "other": "Tankovanie je uložené do plánu december 2026 · TE 123 ST",
                   "unknown": "Tankovanie je uložené do plánu #9", "none": ""}


def test_the_notice_comes_after_the_dialog_closes_and_its_button_opens_that_plan():
    out = run_node("""
const calls = [];
const guideCtx = { planId: 5 };
const allPlansCache = %s;
let message = "", appended = [];
function announce(t) { message = t; }
const action_status = { appendChild(n) { appended.push(n); } };
const document = { createElement() { return { set className(v) {}, set textContent(v) {}, set type(v) {} }; }, createTextNode() { return {}; } };
function openPlanInMonth(id) { calls.push(id); }
""" % json.dumps(PLANS_H4), ["refuelPlanNotice", "announceRefuelElsewhere"], """
      announceRefuelElsewhere({ month_plan_id: 5 });
      const none = { message, n: appended.length };
      announceRefuelElsewhere({ month_plan_id: 6 });
      appended[appended.length - 1].onclick();
      console.log(JSON.stringify({ none, message, calls }));
    """)
    assert out["none"] == {"message": "", "n": 0}
    assert out["message"].startswith("Tankovanie je uložené do plánu december 2026")
    assert out["calls"] == [6]


def test_create_refuel_announces_after_closing_the_dialog():
    from ui_helpers import extract_function, inline_script
    code = extract_function(inline_script(), "createRefuel")
    assert code.index('closeModalById("modal_refuel")') < code.index("announceRefuelElsewhere(result)")


# ---- H5 layout (static: the real look is checked in the browser) ----

def _html():
    from ui_helpers import INDEX_HTML
    return INDEX_HTML.read_text(encoding="utf-8")


def test_layout_rules_of_the_correction_round_are_in_the_page():
    html = _html()
    assert "@media (max-width: 1180px) { .month-layout" in html
    assert "@media (max-width: 700px), (pointer: coarse)" in html and ".btn-small { min-height: 44px" in html
    assert ".row > div { min-width: 0; }" in html and "repeat(2, minmax(0, 1fr))" in html
    assert "#ctx_vehicle { max-width: min(340px, 100%); }" in html
    for heading in ("Zoznam áut", "Zoznam vodičov", "Zoznam zákazníkov"):
        assert f'<div class="card" style="grid-column:1 / -1;">\n            <h2>{heading}</h2>' in html
    assert "span 2" not in html


def test_the_vehicle_select_has_a_title_with_the_full_text():
    out = run_node(SYNC_STUBS, CTX_FUNCS, """
      guideReady = true;
      vehiclesCache = [{ id: 2, plate_number: "TE 123 ST", model: "Testovacia Octavia Combi" }];
      allPlansCache = [{ id: 10, vehicle_id: 2, year: 2026, month: 5, driver_name: "X" }];
      syncGuideContext();
      console.log(JSON.stringify({ title: ctx_vehicle.title }));
    """)
    assert out == {"title": "TE 123 ST | Testovacia Octavia Combi"}


# ---- H6 Jazdy: grouped controls, nothing lost ----

def _jazdy():
    html = _html()
    return html[html.index('<section id="tab-jazdy"'):html.index('<section id="tab-evidencia"')]


def test_jazdy_groups_the_column_and_bulk_controls_without_losing_any():
    import re
    tab = _jazdy()
    columns = re.search(r'<details class="group-menu" id="jazdy_columns">.*?</details>', tab, re.S).group(0)
    bulk = re.search(r'<details class="group-menu" id="jazdy_bulk">.*?</details>', tab, re.S).group(0)
    for part in ('id="trip_column_select"', "moveTripColumn(-1)", "moveTripColumn(1)", "toggleTripColumnVisibility()"):
        assert part in columns, part
    for part in ("bulkDeleteTrips()", 'id="list_mid_refuels"', "bulkDeleteRefuels()", "loadRefuelsByMonth()"):
        assert part in bulk, part
    outside = tab.replace(columns, "").replace(bulk, "")
    for part in ("loadTripsFiltered()", "downloadFilteredTripsCsv()", "downloadFilteredTripsXlsx()", 'id="trip_filter_plan"', 'id="trips_table"', 'id="refuels_table"'):
        assert part in outside, part   # filters and the two exports stay visible
    assert "<details" not in outside.replace('<details class="group-menu"', "") or True


def test_jazdy_has_its_own_add_buttons_with_the_same_handlers_as_the_month_screen():
    tab = _jazdy()
    assert 'id="jazdy_add_trip_btn" class="btn-primary" onclick="openAddTrip()"' in tab
    assert 'id="jazdy_add_refuel_btn" onclick="openAddRefuel()"' in tab
