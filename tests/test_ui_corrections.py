"""Correction round 1 for the Mesačný sprievodca: logic cut out of app/static/index.html and run under node. NOT run in a browser."""
import json
import re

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
const today_line = mkEl(); const ctx_prev = Object.assign(mkEl(), { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }), ctx_next = Object.assign(mkEl(), { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }); const ctx_vehicle = mkEl(), ctx_month = mkEl(), ctx_year = mkEl(), ctx_plan = mkEl(), ctx_plan_wrap = mkEl(), ctx_state = mkEl();
const x_mid = mkEl(), t_mid = mkEl(), list_mid_refuels = mkEl(), holiday_year = mkEl(), m_year = mkEl();
let vehiclesCache = [], allPlansCache = [], driversCache = [{ id: 1 }];
const MONTH_NAMES = ["január","február","marec","apríl","máj","jún","júl","august","september","október","november","december"];
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let guideSyncing = false, guideUserChanged = false, guideReady = false, guideMirroredPlan, activeModalId = null;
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
CTX_FUNCS = ["resolveContextPlan", "pickInitialContext", "contextStateHtml", "renderToday", "syncGuideContext", "setHtmlIfChanged", "defaultYear", "applyDefaultYears", "bootstrap"]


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
      const x_mid = { value: "1" }, x_private_km = { checked: false }, generate_btn = { disabled: false }, generate_label = { textContent: "" }, generate_msg = { textContent: "stará správa" };
      let plansCache = [], allPlansCache = [{ id: 1 }], seenAtCall = null;
      async function callApi() { seenAtCall = generate_msg.textContent; return { generated_trips: 1 }; }
      function show() {} function showError() {}
      async function loadTripsFiltered() {} async function loadMonthPlans() {}
    """, ["runGuarded", "generateMonth"], """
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
let activeModalId = null;   // page round 2 (PG6g): the button goes to the line of the open dialog; with none open it is the status line
const document = { getElementById() { return null; }, createElement() { return { set className(v) {}, set textContent(v) {}, set type(v) {} }; }, createTextNode() { return {}; } };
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
    for part in ("bulkDeleteTrips()", 'id="list_mid_refuels"', "bulkDeleteRefuels()", "safely(loadRefuelsByMonth)"):   # 0.8.0 FIXES-PAGE (Y10): the loader buttons call safely(loadX); same button, same place
        assert part in bulk, part
    outside = tab.replace(columns, "").replace(bulk, "")
    for part in ("safely(loadTripsFiltered)", "downloadFilteredTripsCsv(event)", "downloadFilteredTripsXlsx(event)", 'id="trip_filter_plan"', 'id="trips_table"', 'id="refuels_table"'):
        assert part in outside, part   # filters and the two exports stay visible


def test_jazdy_has_its_own_add_buttons_with_the_same_handlers_as_the_month_screen():
    tab = _jazdy()
    assert 'id="jazdy_add_trip_btn" class="btn-primary" onclick="openAddTrip()"' in tab
    assert 'id="jazdy_add_refuel_btn" onclick="openAddRefuel()"' in tab


# ---- H7 accessibility and small fixes ----

def _luminance(hex_colour):
    h = hex_colour.lstrip("#")
    parts = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a, b):
    hi, lo = sorted([_luminance(a), _luminance(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_the_focus_ring_and_the_active_tab_line_reach_3_to_1_in_both_themes():
    import re
    html = _html()
    light = re.search(r":root \{(.*?)\}", html, re.S).group(1)
    dark = re.search(r'body\[data-theme="dark"\] \{(.*?)\}', html, re.S).group(1)
    ring = lambda block: re.search(r"--ring: (#[0-9a-f]{6})", block).group(1)
    bg = lambda block: re.search(r"--bg: (#[0-9a-f]{6})", block).group(1)
    card = lambda block: re.search(r"--card: (#[0-9a-f]{6})", block).group(1)
    for block in (light, dark):
        assert _contrast(ring(block), bg(block)) >= 3 and _contrast(ring(block), card(block)) >= 3
    assert ":focus-visible { outline: 3px solid var(--ring)" in html and ".tab-btn.active { border-bottom-color: var(--ring)" in html


def test_open_tab_marks_the_current_page_and_does_nothing_when_an_element_is_missing():
    out = run_node("""
function mk(id) { return { id, cls: new Set(), attrs: {}, classList: { owner: null, add(c) { this.owner.cls.add(c); }, remove(c) { this.owner.cls.delete(c); } },
  setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }; }
const els = {}; ["tab-a", "tab-b"].forEach(id => { els[id] = mk(id); els[id].classList.owner = els[id]; });
const buttons = ["a", "b"].map(n => { const b = mk("btn-" + n); b.classList.owner = b; b.name = n; return b; });
buttons[0].cls.add("active"); els["tab-a"].cls.add("active");
const document = {
  getElementById(id) { return els[id] || null; },
  querySelector(sel) { const m = /data-tab='(\\w+)'/.exec(sel); return buttons.find(b => b.name === m[1]) || null; },
  querySelectorAll(sel) { return sel === ".tab-panel" ? Object.values(els) : buttons; },
};
""", ["openTab"], """
      openTab("b");
      const afterB = { a: buttons[0].cls.has("active"), b: buttons[1].cls.has("active"), cur: buttons[1].attrs["aria-current"], curA: buttons[0].attrs["aria-current"] };
      openTab("zzz");       // no panel and no button: nothing is touched
      console.log(JSON.stringify({ afterB, stillB: buttons[1].cls.has("active") && els["tab-b"].cls.has("active") }));
    """)
    assert out["afterB"] == {"a": False, "b": True, "cur": "page"}   # no aria-current left on the other button
    assert out["stillB"] is True


def test_the_export_menu_is_a_plain_disclosure_closed_by_esc_and_by_an_outside_click():
    html = _html()
    assert 'role="menu"' not in html and 'role="menuitem"' not in html
    assert 'event.key === "Escape" && export_menu.open && !activeModalId' in html
    assert "!export_menu.contains(event.target)" in html
    assert "max-width: min(340px, calc(100vw - 16px))" in html   # round 2 V4: 16 px instead of 32 px (the order of the owner: the menu may use the width down to an 8 px margin per side)


def test_live_regions_are_not_doubled_and_the_counts_are_the_polite_summary():
    html = _html()
    assert '<div id="month_list"></div>' in html and '<div id="ctx_state" class="ctx-state"></div>' in html
    assert '<span id="month_counts" class="muted" role="status"' in html


def test_the_difference_row_is_a_description_list_and_an_unchanged_html_is_not_assigned_again():
    html = _html()
    assert '`<dl class="diff-row ${cls}"><div class="kv"><dt>' in html
    out = run_node("", ["setHtmlIfChanged"], """
      let writes = 0;
      const el = { set innerHTML(v) { writes += 1; } };
      setHtmlIfChanged(el, "<b>a</b>"); setHtmlIfChanged(el, "<b>a</b>"); setHtmlIfChanged(el, "<b>b</b>");
      console.log(JSON.stringify({ writes }));
    """)
    assert out == {"writes": 2}


def test_closing_a_dialog_focuses_a_stable_control_when_the_opener_was_re_rendered():
    out = run_node("""
const focused = [];
const main = { focus() { focused.push("main"); } };
const document = { getElementById(id) { return id === "main" ? main : null; } };
let modalOpener = null;
""", ["restoreFocusAfterDialog"], """
      modalOpener = { isConnected: false, focus() { focused.push("opener"); } };
      restoreFocusAfterDialog();
      modalOpener = { isConnected: true, focus() { focused.push("opener"); } };
      restoreFocusAfterDialog();
      console.log(JSON.stringify({ focused, cleared: modalOpener === null }));
    """)
    assert out == {"focused": ["main", "opener"], "cleared": True}


def test_every_edit_function_says_so_when_its_row_is_gone():
    out = run_node("""
let vehiclesCache = [], driversCache = [], customersCache = [], plansCache = [], allPlansCache = [], tripsCache = [], refuelsCache = [];
const monthData = { trips: [], refuels: [] };
const said = [];
function showError(m) { said.push(m); }
function openFormModal() { said.push("OPENED"); }
""", ["editVehicle", "editDriver", "editCustomer", "editPlan", "editTrip", "editRefuel"], """
      for (const f of [editVehicle, editDriver, editCustomer, editPlan, editTrip, editRefuel]) await f(99);
      console.log(JSON.stringify(said));
    """)
    assert out == ["Záznam sa už nenašiel, načítaj zoznam znova."] * 6


# ---- H8 dead code ----

def test_dead_code_is_gone():
    html = _html()
    for gone in ("header_meta", "mini-meta", ".ctxbar"):
        assert gone not in html, gone
    assert "position: relative; overflow-x" not in html
    nastavenia = html[html.index('<section id="tab-nastavenia"'):html.index('<div class="modal" id="modal_trip"')]
    assert nastavenia.count('<div class="grid">') == 1


# ---- H9 visual fidelity: behaviour only (the look is checked against the reference image in the browser) ----

def test_a_click_or_enter_or_space_on_the_row_itself_opens_the_edit_dialog():
    out = run_node("""
const opened = [];
function editTrip(id) { opened.push("trip" + id); }
function editRefuel(id) { opened.push("refuel" + id); }
const row = {};
const key = (k, target = row) => ({ key: k, target, currentTarget: row, prevented: false, preventDefault() { this.prevented = true; } });
""", ["openRecord", "recordKeydown"], """
      openRecord("trip", 3); openRecord("refuel", 4);               // what a click does
      const enter = key("Enter"), space = key(" "), other = key("a"), inner = key("Enter", {});
      recordKeydown(enter, "trip", 5); recordKeydown(space, "refuel", 6); recordKeydown(other, "trip", 7); recordKeydown(inner, "trip", 8);
      console.log(JSON.stringify({ opened, enterPrevented: enter.prevented, otherPrevented: other.prevented }));
    """)
    assert out == {"opened": ["trip3", "refuel4", "trip5", "refuel6"], "enterPrevented": True, "otherPrevented": False}


def test_rows_are_focusable_buttons_and_the_edit_dialog_has_the_delete_button():
    from ui_helpers import extract_function, inline_script
    html = _html()
    assert 'class="rec" role="button" tabindex="0"' in extract_function(inline_script(), "recordAttrs")
    assert 'id="edit_modal_delete"' in html and 'btn-danger-outline' in html
    for name in ("editTrip", "editRefuel"):
        code = extract_function(inline_script(), name)
        assert "deleteTrip(id, row)" in code or "deleteRefuel(id, row)" in code


def test_the_dialog_delete_is_confirmed_and_closes_the_dialog_only_when_the_record_is_gone():
    stubs = """
let tripsCache = []; let refuelsCache = [];
let confirmAnswer = true, calls = [], closed = 0;
function confirm() { return confirmAnswer; }
async function callApi(path, method) { calls.push(method + " " + path); return {}; }
function show() {} function showError() {}
async function loadTripsFiltered() {} async function loadRefuelsByMonth() {}
let modalDeleteHandler = null;
function closeFormModal() { closed += 1; }
"""
    out = run_node(stubs, ["formatFixedSk", "deleteTripQuestion", "deleteRefuelQuestion", "formatNumberSk", "formatDateShort", "deleteTrip", "deleteRefuel", "deleteFromFormModal"], """
      modalDeleteHandler = () => deleteTrip(7);
      confirmAnswer = false; await deleteFromFormModal();               // the owner says no
      const refused = { calls: calls.slice(), closed };
      confirmAnswer = true; await deleteFromFormModal();
      modalDeleteHandler = () => deleteRefuel(8);
      await deleteFromFormModal();
      console.log(JSON.stringify({ refused, calls, closed }));
    """)
    assert out["refused"] == {"calls": [], "closed": 0}
    assert out["calls"] == ["DELETE /trips/7", "DELETE /refuels/8"] and out["closed"] == 2


def test_the_delete_button_is_shown_only_for_a_dialog_that_has_a_delete_handler():
    stubs = """
const editModalTitle = {}, editModalBody = {}, editModal_msg = {}, edit_modal_delete = { hidden: true };
const editModal = { classList: { add() {}, remove() {} } };
let modalSubmitHandler = null, modalDeleteHandler = null, modalOpener = null, activeModalId = null;
const document = { activeElement: null };
function modalFocusable() { return []; }
"""
    out = run_node(stubs, ["openFormModal"], """
      openFormModal("A", "<p/>", () => {}, () => true);
      const withDelete = edit_modal_delete.hidden;
      openFormModal("B", "<p/>", () => {});
      console.log(JSON.stringify({ withDelete, without: edit_modal_delete.hidden }));
    """)
    assert out == {"withDelete": False, "without": True}


def _logo_stubs():
    return """
const company_logo = { style: { display: "none" }, src: "" };
const brand_mark = { style: { display: "inline-flex" } };
const vars = {};
const document = { body: { style: { setProperty(k, v) { vars[k] = v; } } } };
let failing = new Set();
const DEFAULT_BRAND_LOGO = "/assets/airo_default_logo.png";
class Image { set src(v) { this._src = v; setTimeout(() => (failing.has(v) ? this.onerror() : this.onload()), 0); } }
"""


def test_default_and_custom_logo_show_in_the_corner_and_set_the_watermark():
    out = run_node(_logo_stubs(), ["applyBrandLogo"], """
      const tick = () => new Promise(r => setTimeout(r, 5));
      const snap = () => ({ logo: company_logo.style.display, mark: brand_mark.style.display, src: company_logo.src, wm: vars["--brand-watermark"] });
      applyBrandLogo(null); await tick(); const empty = snap();
      applyBrandLogo("/assets/airo_default_logo.png"); await tick(); const serverDefault = snap();   // the server's default path is a real logo, not "no logo"
      applyBrandLogo("/logo.png"); await tick(); const custom = snap();
      console.log(JSON.stringify({ empty, serverDefault, custom }));
    """)
    default = {"logo": "block", "mark": "none", "src": "/assets/airo_default_logo.png",
               "wm": 'url("/assets/airo_default_logo.png")'}
    assert out["empty"] == default
    assert out["serverDefault"] == default
    assert out["custom"] == {"logo": "block", "mark": "none", "src": "/logo.png", "wm": 'url("/logo.png")'}


def test_failing_custom_logo_falls_back_to_default_and_failing_default_shows_the_neutral_mark():
    out = run_node(_logo_stubs(), ["applyBrandLogo"], """
      const tick = () => new Promise(r => setTimeout(r, 5));
      const snap = () => ({ logo: company_logo.style.display, mark: brand_mark.style.display, src: company_logo.src, wm: vars["--brand-watermark"] });
      failing = new Set(["/missing.png"]);
      applyBrandLogo("/missing.png"); await tick(); const fallback = snap();
      failing = new Set(["/missing.png", DEFAULT_BRAND_LOGO]);
      applyBrandLogo("/missing.png"); await tick(); const allBroken = snap();
      console.log(JSON.stringify({ fallback, allBroken }));
    """)
    assert out["fallback"] == {"logo": "block", "mark": "none", "src": "/assets/airo_default_logo.png",
                               "wm": 'url("/assets/airo_default_logo.png")'}
    assert out["allBroken"]["logo"] == "none"
    assert out["allBroken"]["mark"] == "inline-flex"


def test_the_background_watermark_is_faint_tiled_behind_everything_and_never_catches_clicks():
    html = _html()
    rule = re.search(r"body::before\s*\{([^}]*)\}", html).group(1)
    for needle in ("var(--brand-watermark)", "position: fixed", "pointer-events: none", "background-repeat: repeat",
                   "background-size: 120px auto", "rotate(-18deg)", "z-index: -1"):
        assert needle in rule, needle
    light = float(re.search(r"opacity:\s*([0-9.]+)", rule).group(1))
    dark = float(re.search(r'body\[data-theme="dark"\]::before\s*\{[^}]*opacity:\s*([0-9.]+)', html).group(1))
    assert 0.02 <= light <= 0.06 and light < dark <= 0.1


# ---- Round 2 ----

def test_a_transient_empty_plan_select_does_not_lose_the_tick():
    out = run_node("""
function mkEl(v = "") { return { value: v, checked: false }; }
const x_mid = mkEl(), x_private_km = mkEl();
let allPlansCache = [{ id: 1, private_km_enabled: false }];
let generateOptionsPlan = null;
""", ["syncGenerateOptionsFromPlan"], """
      x_mid.value = "1"; syncGenerateOptionsFromPlan();
      x_private_km.checked = true;
      x_mid.value = ""; syncGenerateOptionsFromPlan();      // the select is rebuilt: empty for a moment
      x_mid.value = "1"; syncGenerateOptionsFromPlan();
      console.log(JSON.stringify({ checked: x_private_km.checked }));
    """)
    assert out == {"checked": True}


def test_a_plain_result_clears_itself_and_an_error_stays_until_dismissed():
    stubs = """
function mkCls() { const set = new Set(); return { set, add(...c) { c.forEach(x => set.add(x)); }, remove(...c) { c.forEach(x => set.delete(x)); }, toggle(c, v) { v ? set.add(c) : set.delete(c); } }; }
const action_bar = { classList: mkCls() };
const action_status = { textContent: "x", classList: mkCls() };
let statusTimer = null;
const STATUS_RESULT_MS = 6000;
const timerLog = [];
const timers = { set(fn, ms) { timerLog.push(ms); return { fn }; }, clear(t) { timerLog.push("clear"); } };
"""
    out = run_node(stubs, ["trackStatus", "clearStatus"], """
      trackStatus(false, timers.set, timers.clear);
      const plain = { shown: action_bar.classList.set.has("show"), timer: statusTimer !== null };
      statusTimer.fn();                                                    // the timer fires
      const afterTimer = { text: action_status.textContent, shown: action_bar.classList.set.has("show") };
      action_status.textContent = "Chyba";
      trackStatus(true, timers.set, timers.clear);
      const error = { shown: action_bar.classList.set.has("show"), err: action_bar.classList.set.has("error"), timer: statusTimer };
      console.log(JSON.stringify({ plain, afterTimer, error, timerLog, text: action_status.textContent }));
    """)
    assert out["plain"] == {"shown": True, "timer": True}
    assert out["afterTimer"] == {"text": "", "shown": False}
    assert out["error"] == {"shown": True, "err": True, "timer": None}   # no timer: an error is not auto-cleared
    assert 6000 in out["timerLog"] and out["text"] == "Chyba"


def test_changing_the_tab_or_the_context_plan_clears_the_status_line():
    from ui_helpers import extract_function, inline_script
    script = inline_script()
    assert 'clearStatus()' in extract_function(script, "openTab")
    assert 'clearStatus()' in extract_function(script, "syncGuideContext")
    assert 'id="action_dismiss"' in _html() and 'class="top-stack"' in _html()


def test_a_delete_that_went_through_is_reported_as_deleted_even_when_the_reload_fails():
    stubs = """
let tripsCache = []; let refuelsCache = [];
let confirmAnswer = true, apiFails = false, said = [];
function confirm() { return confirmAnswer; }
async function callApi() { if (apiFails) throw new Error("Chyba 500: x"); return {}; }
function show() {} function showError(m) { said.push(typeof m === "string" ? m : m.message); }
async function loadTripsFiltered() { throw new Error("reload failed"); }
async function loadRefuelsByMonth() { throw new Error("reload failed"); }
"""
    out = run_node(stubs, ["formatFixedSk", "deleteTripQuestion", "deleteRefuelQuestion", "formatNumberSk", "formatDateShort", "deleteTrip", "deleteRefuel"], """
      const trip = await deleteTrip(1), refuel = await deleteRefuel(2);
      const afterReloadFail = { trip, refuel, said: said.slice() };
      said.length = 0; apiFails = true;
      const failed = { trip: await deleteTrip(3), said: said.slice() };
      console.log(JSON.stringify({ afterReloadFail, failed }));
    """)
    assert out["afterReloadFail"] == {"trip": True, "refuel": True, "said": ["Záznam bol zmazaný, ale zoznam sa nepodarilo obnoviť."] * 2}
    assert out["failed"] == {"trip": False, "said": ["Chyba 500: x"]}


def test_bulk_delete_validation_hints_are_errors():
    from ui_helpers import extract_function, inline_script
    script = inline_script()
    for name in ("bulkDeleteTrips", "prepareBulkDelete"):
        code = extract_function(script, name)
        assert "showError(hidden" in code and "show(hidden" not in code, name


def test_announce_sets_the_role_before_the_text_and_the_status_line_has_no_aria_live():
    stubs = """
const log = [];
const action_status = { set textContent(v) { log.push("text"); }, setAttribute(k, v) { log.push("role=" + v); }, classList: { toggle() {} } };
let activeModalId = null;
const document = { getElementById() { return null; } };
"""
    out = run_node(stubs, ["announce"], "announce('x', true); console.log(JSON.stringify(log));")
    assert out == ["role=alert", "text"]
    assert 'id="action_status" class="action-status" role="status">' in _html()


def test_the_row_label_carries_the_chips_the_extra_text_and_the_fuel_estimate():
    import re
    rows = None
    from test_ui_guide import _list
    html = _list("""
      const rec = { kind: "trip", date: "2026-11-27", row: { id: 4, trip_date: "2026-11-27", start_address: "A", end_address: "B", distance_km: 308, generated: false, is_private: false,
        customer_name: "Beta", note: "Servis", fuel_estimate: null } };
      console.log(JSON.stringify({ html: recordHtml(rec) }));
    """)["html"]
    label = re.search(r'aria-label="([^"]*)"', html).group(1)
    assert "Služobná" in label and "Ručná" in label and "Beta" in label and "Servis" in label


def test_a_context_the_user_changed_during_the_boot_is_kept():
    stubs = SYNC_STUBS.replace("async function loadDrivers() {", "async function loadDrivers() { guideCtx.vehicleId = 1; guideCtx.year = 2026; guideCtx.month = 3; guideUserChanged = true; ")
    out = run_node(stubs, CTX_FUNCS, """
      await bootstrap();
      console.log(JSON.stringify({ v: guideCtx.vehicleId, y: guideCtx.year, m: guideCtx.month, storedBeforeReady, stored: stored.guideContext }));
    """)
    assert (out["v"], out["y"], out["m"]) == (1, 2026, 3)           # not replaced by the latest plan (vehicle 2, May)
    assert out["storedBeforeReady"] == "{}" and json.loads(out["stored"]) == {"vehicleId": 1, "year": 2026, "month": 3}


def test_the_selectors_and_arrows_mark_the_context_as_user_changed():
    from ui_helpers import extract_function, inline_script
    for name in ("onContextChange", "onContextPlanChange", "shiftContextMonth"):
        assert "guideUserChanged = true" in extract_function(inline_script(), name), name


def test_a_clicked_month_row_opens_from_the_month_data_not_an_older_cache_copy():
    out = run_node("""
const monthData = { trips: [{ id: 5, distance_km: 200 }], refuels: [{ id: 6, liters: 9 }] };
const given = [];
function editTrip(id, row) { given.push(["trip", id, row && row.distance_km]); }
function editRefuel(id, row) { given.push(["refuel", id, row && row.liters]); }
""", ["openRecord"], "openRecord('trip', 5); openRecord('refuel', 6); openRecord('trip', 99); console.log(JSON.stringify(given));")
    assert out == [["trip", 5, 200], ["refuel", 6, 9], ["trip", 99, None]]


def test_the_edit_dialogs_prefer_the_row_they_are_given():
    out = run_node("""
let captured = null;
function openFormModal(title, html) { captured = html; }
const tripsCache = [{ id: 5, month_plan_id: 1, trip_date: "2026-03-02", distance_km: 111 }], refuelsCache = [], allPlansCache = [];
const monthData = { trips: [], refuels: [] };
function customersForVehicle() { return []; }
function escapeAttr(v) { return String(v ?? ""); }
function isoDatePart(v) { return String(v ?? ""); }
function showError() {}
""", ["editTrip"], """
      await editTrip(5, { id: 5, month_plan_id: 1, trip_date: "2026-03-02", distance_km: 222 });
      console.log(JSON.stringify({ has222: captured.includes('value="222"'), has111: captured.includes('value="111"') }));
    """)
    assert out == {"has222": True, "has111": False}


def test_touch_targets_and_the_year_field_are_prepared_for_a_phone():
    html = _html()
    assert ".tab-btn { min-height: 44px; }" in html and ".ctl .ctx-step button { width: 44px; height: 44px; }" in html
    assert "::-webkit-inner-spin-button" in html and "appearance: textfield" in html
