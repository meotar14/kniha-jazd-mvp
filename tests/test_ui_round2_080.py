"""0.8.0 round 2 (page stream): behaviour tests of the corrections after the delta review and the real-browser verification.

Same style as test_ui_round1_080.py: pieces of the inline script of app/static/index.html run under node with stubs.
"""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()

# ---------------------------------------------------------------- R4 + R8: focus capture of the login card

CARD_STUBS = """
const focusLog = [];
function mkEl(id) { return { id, value: "", textContent: "", attrs: {}, classList: { add() {}, remove() {}, toggle() {}, contains() { return true; } }, isConnected: true,
  setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute() {}, focus() { focusLog.push(id); }, contains(el) { return el === this || (this.children || []).includes(el); }, children: [] }; }
const login_view = mkEl("login_view"), login_lead = mkEl("login_lead"), login_error = mkEl("login_error"), change_error = mkEl("change_error"), login_password = mkEl("login_password");
const login_name = mkEl("login_name"), change_name = mkEl("change_name"), change_current = mkEl("change_current"), change_new = mkEl("change_new"), change_repeat = mkEl("change_repeat"), start_error_retry = mkEl("start_error_retry");
login_view.children = [login_name, login_password, change_current];
const document = { activeElement: null, body: mkEl("body") };
function stopLoginWait() {} function setLoginMode() {} function setAppInert() {} function fillLoginVersion() {}
"""
CARD_FUNCS = ["auth", "showLoginCard", "hideLoginCard"]


@needs_node
def test_login_card_remembers_the_outside_focus_once_and_ignores_focus_inside_the_card():
    out = run_node(CARD_STUBS, CARD_FUNCS, """
      const opener = mkEl("opener");
      document.activeElement = opener;
      showLoginCard({});                                   // first show: the opener is remembered
      document.activeElement = login_password;             // the user is typing in the card
      showLoginCard({ mustChange: true });                 // second show for another mode: the focus is inside the card, nothing is captured
      const kept = auth.returnFocus && auth.returnFocus.id;
      focusLog.length = 0;
      hideLoginCard();
      const back = focusLog.slice();
      // the card is shown with the focus already inside it and nothing remembered: nothing to give back (no field of the card is "returned to")
      document.activeElement = login_name; auth.returnFocus = null;
      showLoginCard({});
      console.log(JSON.stringify({ kept, back, inside: auth.returnFocus === null }));
    """)
    assert out == {"kept": "opener", "back": ["opener"], "inside": True}


# ---------------------------------------------------------------- R6: the restore line is set at startup and on pageshow

@needs_node
def test_restore_line_follows_a_box_that_the_browser_kept_ticked():
    out = run_node("""
const backup_replace = { checked: true }; const backup_restore_line = { textContent: "", classList: { toggle(c, on) { this.on = on; } } };
const getSelectedBackupSections = () => new Array(8).fill("x");
""", ["restoreModeInfo", "updateRestoreLine"], """
      updateRestoreLine();
      const kept = { text: backup_restore_line.textContent, danger: backup_restore_line.classList.on };
      backup_replace.checked = false; updateRestoreLine();
      console.log(JSON.stringify({ kept, merge: backup_restore_line.textContent }));
    """)
    assert out["kept"]["danger"] is True and out["kept"]["text"] != out["merge"]


def test_restore_line_is_updated_at_startup_and_on_pageshow():
    assert re.search(r'^\s*updateRestoreLine\(\);\n\s*window\.addEventListener\("pageshow", updateRestoreLine\);', SCRIPT, re.M)


# ---------------------------------------------------------------- R7: an in-flight create/reset survives close and reopen of the dialog

def _dialog_stubs():
    from test_ui_round1_080 import _dialog_stubs as stubs
    return stubs()


@needs_node
def test_reopened_user_dialog_cannot_send_a_second_request_while_the_first_is_on_its_way():
    out = run_node(_dialog_stubs(), ["esc", "escapeAttr", "submitUserDialog", "showUserResult", "openUserDialog", "closeUserDialog", "fillGeneratedPassword"], """
      openUserDialog("create", null);
      u_name.value = "anna"; u_password.value = "Abcdefghjkmnpqrs";
      let release; gate = new Promise(r => { release = r; });
      const p = submitUserDialog({ preventDefault() {} });
      closeUserDialog(); openUserDialog("create", null);
      u_name.value = "anna"; u_password.value = "Abcdefghjkmnpqrs";
      await submitUserDialog({ preventDefault() {} });            // second submit while the first is still on its way
      const during = calls.length;
      release(); await p;
      u_name.value = "ben"; u_password.value = "Abcdefghjkmnpqrs";
      await submitUserDialog({ preventDefault() {} });            // after the first answer a new submit goes out again
      console.log(JSON.stringify({ during, after: calls.length }));
    """)
    assert out == {"during": 1, "after": 2}, out


# ---------------------------------------------------------------- V1b: a lock countdown never blocks the login form

@needs_node
def test_submit_during_the_countdown_sends_a_request_and_a_200_logs_in_at_once():
    from test_ui_auth080 import LOGIN_STUBS, LOGIN_FUNCS
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      reply = { status: 429, body: { detail: "Prihlásenie je dočasne zamknuté, skús o 30 s.", retry_after: 30 } };
      login_name.value = "anna"; login_password.value = "x";
      await submitLogin({ preventDefault() {} });
      const first = { calls: fetchCalls.length, wait: auth.wait && auth.wait.total, aria: login_submit.getAttribute("aria-disabled"), announce: login_announce.textContent };
      reply = { status: 429, body: { detail: "Prihlásenie je dočasne zamknuté, skús o 12 s.", retry_after: 12 } };
      login_password.value = "second-try";
      await submitLogin({ preventDefault() {} });                       // a submit while the countdown runs is sent
      const second = { calls: fetchCalls.length, wait: auth.wait && auth.wait.total, name: login_name.value, pw: login_password.value, announce: login_announce.textContent };
      reply = { status: 401, body: { detail: "Meno alebo heslo nie je správne." } };
      await submitLogin({ preventDefault() {} });
      const wrong = { wait: auth.wait, err: login_error.textContent, ring: login_wait.cls.has("show") };
      reply = { status: 429, body: { retry_after: 20 } }; await submitLogin({ preventDefault() {} });
      reply = { status: 200, body: { name: "x", role: "admin", emergency: true } };
      const before = fetchCalls.length;
      await submitLogin({ preventDefault() {} });                       // the correct (emergency) password during a running countdown
      console.log(JSON.stringify({ first, second, wrong, sent: fetchCalls.length > before, entered: typeof entered !== "undefined" ? entered : null, waitAfter: auth.wait }));
    """)
    assert out["first"]["calls"] == 1 and out["first"]["wait"] == 30 and out["first"]["aria"] is None
    assert out["second"]["calls"] == 2 and out["second"]["wait"] == 12 and out["second"]["name"] == "anna" and out["second"]["pw"] == "second-try"
    assert out["second"]["announce"] == "Prihlásenie je dočasne zamknuté, skús o 12 s."
    assert out["wrong"] == {"wait": None, "err": "Meno alebo heslo nie je správne.", "ring": False}
    assert out["sent"] is True


# ---------------------------------------------------------------- V2: the forced-change card has a way out

def test_forced_change_card_has_a_visible_sign_out_button():
    card = HTML[HTML.index('<form id="change_form"'):HTML.index("</form>", HTML.index('<form id="change_form"'))]
    assert re.search(r'<button id="change_signout"[^>]*type="button"[^>]*onclick="signOut\(\)">Odhlásiť sa</button>', card)
    assert card.index('id="change_submit"') < card.index('id="change_signout"')   # the main action first, the way out after it


@needs_node
def test_sign_out_from_the_card_shows_a_failure_in_the_card_not_behind_it():
    out = run_node("""
const shown = []; function showError(m) { shown.push(m); } const change_error = { textContent: "" }; const location = { reload() { shown.push("reload"); } };
async function fetch() { return { status: 500 }; }
""", ["auth", "signOut"], """
      auth.prompting = true; await signOut();
      const inCard = { err: change_error.textContent, shown: shown.splice(0) };
      auth.prompting = false; await signOut();
      console.log(JSON.stringify({ inCard, plain: shown }));
    """)
    assert out["inCard"] == {"err": "Odhlásenie sa nepodarilo, skús to znova.", "shown": []}
    assert out["plain"] == ["Odhlásenie sa nepodarilo, skús to znova."]


# ---------------------------------------------------------------- V3: a demoted admin's open page follows the new role

ROLE_STUBS = """
let sessionNow = { name: "anna", role: "user", display_name: null, emergency: false }; const calls = []; const said = []; const applied = []; const rendered = []; let reloads = 0, lost = 0;
async function fetch(path, cfg) {
  calls.push(path);
  if (path === "/auth/session") return { ok: true, status: 200, text: async () => JSON.stringify(sessionNow), clone() { return this; } };
  return { ok: false, status: 403, text: async () => JSON.stringify({ detail: "Na túto akciu treba oprávnenie správcu." }), clone() { return { text: async () => JSON.stringify({ detail: "Na túto akciu treba oprávnenie správcu." }) }; } };
}
function applySession(s) { applied.push(s.role); } function renderAccount(s) { rendered.push(s.role); } function onAuthLost() { lost += 1; } function onMustChange() {}
function announce(t, e) { said.push([t, Boolean(e)]); } const out = { textContent: "" };
function showFieldErrors() {}
"""
ROLE_FUNCS = ["auth", "readApiPayload", "apiFetch", "onNotAdmin", "apiErrorText", "apiFailure", "validationDetailText", "callApi", "showError"]


@needs_node
def test_a_403_admin_only_answer_rereads_the_session_once_and_the_page_loses_its_admin_cards():
    out = run_node(ROLE_STUBS, ROLE_FUNCS, """
      auth.session = { name: "anna", role: "admin" };
      let err = null;
      try { await callApi("/users", "POST", { name: "x" }); } catch (e) { err = e; showError(e); }
      const first = { sessionReads: calls.filter(c => c === "/auth/session").length, applied: applied.slice(), rendered: rendered.slice(), said: said.slice(), role: auth.session.role, roleChanged: err.roleChanged };
      try { await callApi("/users", "POST", { name: "y" }); } catch (e) { showError(e); }   // later 403: the page is not admin any more, no new read
      console.log(JSON.stringify({ first, reads: calls.filter(c => c === "/auth/session").length, said: said.length }));
    """)
    assert out["first"] == {"sessionReads": 1, "applied": ["user"], "rendered": ["user"], "said": [["Tvoja rola sa zmenila.", False]], "role": "user", "roleChanged": True}, out
    assert out["reads"] == 1


@needs_node
def test_a_403_with_an_unchanged_role_changes_nothing():
    out = run_node(ROLE_STUBS, ROLE_FUNCS, """
      auth.session = { name: "anna", role: "admin" }; sessionNow = { name: "anna", role: "admin" };
      try { await callApi("/users", "POST", { name: "x" }); } catch (e) { showError(e); }
      const same = { applied: applied.length, said: said.map(s => s[0]) };
      console.log(JSON.stringify({ same }));
    """)
    assert out["same"] == {"applied": 0, "said": ["Chyba 403: Na túto akciu treba oprávnenie správcu."]}, out


# ---------------------------------------------------------------- V4: the dropdown stays inside the viewport

@needs_node
def test_menu_shift_keeps_the_dropdown_inside_the_viewport_and_leaves_wide_screens_alone():
    out = run_node("", ["menuShift"], """
      console.log(JSON.stringify({ cut: menuShift(-60, 190, 390), right: menuShift(300, 420, 390), fits: menuShift(1000, 1250, 1440), edge: menuShift(8, 258, 390) }));
    """)
    assert out == {"cut": 68, "right": -38, "fits": 0, "edge": 0}


def test_menu_items_are_capped_to_the_viewport_and_placed_on_toggle():
    css = HTML[HTML.index("<style>"):HTML.index("</style>")]
    assert re.search(r"\.menu-items \{[^}]*max-width: min\(340px, calc\(100vw - 16px\)\)", css)
    assert re.search(r'addEventListener\("toggle"[^\n]*placeMenuItems', SCRIPT)


# ---------------------------------------------------------------- V5: another vehicle in the "Nový plán" form does not keep the first vehicle's odometer and base address

PLAN_STUBS = """
let monthPlanStartTouched = false, monthPlanBaseTouched = false;
const m_vid = { value: "1" }, m_did = { value: "5" }, m_year = { value: "2026" }, m_month = { value: "4" }, m_start = { value: "" }, m_base = { value: "" };
const allPlansCache = [
  { vehicle_id: 1, driver_id: 5, year: 2026, month: 3, end_odometer_km: 51000, base_address: "Adresa A 1" },
  { vehicle_id: 2, driver_id: 5, year: 2026, month: 3, end_odometer_km: 7000, base_address: "Adresa B 2" },
];
function applyFreePlanMonth() {} function applyDefaultDriverForSelectedVehicle() {}
"""
PLAN_FUNCS = ["previousMonthPeriod", "findPreviousMonthPlan", "applyPreviousMonthPlanStartOdometer", "applyPreviousMonthPlanBaseAddress", "handleMonthPlanVehicleChange"]


@needs_node
def test_switching_the_vehicle_never_leaves_the_other_vehicles_odometer_or_address():
    out = run_node(PLAN_STUBS, PLAN_FUNCS, """
      const rows = {};
      handleMonthPlanVehicleChange(); rows.a = [m_start.value, m_base.value];                        // vehicle 1: its own previous plan
      m_vid.value = "2"; handleMonthPlanVehicleChange(); rows.b = [m_start.value, m_base.value];     // vehicle 2: its own previous plan, not A's
      m_vid.value = "3"; handleMonthPlanVehicleChange(); rows.c = [m_start.value, m_base.value];     // a vehicle without a previous plan: empty
      m_vid.value = "1"; handleMonthPlanVehicleChange();
      m_start.value = "60000"; monthPlanStartTouched = true; m_base.value = "Moja adresa"; monthPlanBaseTouched = true;
      m_vid.value = "3"; handleMonthPlanVehicleChange(); rows.typed = [m_start.value, m_base.value];  // what the user typed himself stays
      console.log(JSON.stringify(rows));
    """)
    assert out["a"] == ["51000", "Adresa A 1"] and out["b"] == ["7000", "Adresa B 2"]
    assert out["c"] == ["", ""]
    assert out["typed"] == ["60000", "Moja adresa"]


# ---------------------------------------------------------------- V7: a long unbroken word in the base address wraps (checked in a real browser at 390 px: scrollWidth 903/570 -> 390)

def test_plan_detail_rows_wrap_long_words():
    css = HTML[HTML.index("<style>"):HTML.index("</style>")]
    # round 3 G8: the rule was split: the value (dd) keeps min-width 0 + anywhere, the label (dt) gets a minimum width instead
    assert re.search(r"\.kv dd \{[^}]*min-width: 0;[^}]*overflow-wrap: anywhere", css)
    assert re.search(r"\.kv dt \{[^}]*min-width: 7\.5em;[^}]*overflow-wrap: normal", css)   # real browser at 390/360: "Základná adresa" was 38 px, now 120


# ---------------------------------------------------------------- V8: holiday names are not covered by the Akcie column (checked in a real browser at 1440, 1100, 390)

def test_holiday_actions_column_is_not_sticky_and_the_name_wraps():
    css = HTML[HTML.index("<style>"):HTML.index("</style>")]
    assert re.search(r"#holidays_table td\.actions-col \{ position: static;", css)   # round 3 G7: only the cells
    assert re.search(r"#holidays_table th\.actions-col \{ position: sticky; top: 0;", css)
    assert re.search(r"#holidays_table td:nth-child\(3\) \{ white-space: normal; min-width: 150px;", css)


# ---------------------------------------------------------------- V9: one header row at 1440 (real browser: 139 -> 78 px; 760: 197 -> 187; 390: 291 -> 291; 360: 341 -> 291)

def test_header_chip_is_compact_with_the_role_as_a_badge_and_the_menu_stays_above_the_status_bar():
    css = HTML[HTML.index("<style>"):HTML.index("</style>")]
    assert re.search(r"\.chip-role \{[^}]*background: var\(--panel\)[^}]*border-radius", css)
    assert re.search(r"\.ctl-vehicle \{ max-width: 270px; min-width: 0; \}", css)
    assert re.search(r"\.topnav \{ position: relative; z-index: 50;", css)   # round 1 fix kept: the user menu is above .top-stack (40)


# ---------------------------------------------------------------- V10: the month arrows stop at January 2000 and December 2100

MONTH_STUBS = """
const guideCtx = { vehicleId: 1, year: 2000, month: 1, planId: null }; let guideUserChanged = false; const said = []; const synced = [];
const ctx_vehicle = { value: "1" }, ctx_month = { value: "1" }, ctx_year = { value: "2000" };
function announce(t, e) { said.push([t, Boolean(e)]); }
function syncGuideContext() { synced.push([guideCtx.year, guideCtx.month]); ctx_year.value = String(guideCtx.year); }
"""
MONTH_FUNCS = ["shiftPeriod", "yearInRange", "readContextControls", "shiftContextMonth", "onContextChange"]


@needs_node
def test_month_arrows_do_not_leave_the_year_range_and_a_typed_year_outside_it_is_explained():
    out = run_node(MONTH_STUBS, MONTH_FUNCS, """
      shiftContextMonth(-1); const lowEnd = [guideCtx.year, guideCtx.month];
      guideCtx.year = 2100; guideCtx.month = 12; ctx_year.value = "2100"; ctx_month.value = "12"; shiftContextMonth(1); const highEnd = [guideCtx.year, guideCtx.month];
      shiftContextMonth(-1); const inside = [guideCtx.year, guideCtx.month];
      ctx_year.value = "1999"; ctx_month.value = String(guideCtx.month); said.length = 0; onContextChange();
      const typed = { said: said.slice(), year: guideCtx.year, field: ctx_year.value };
      ctx_year.value = "2030"; said.length = 0; onContextChange();
      console.log(JSON.stringify({ lowEnd, highEnd, inside, typed, ok: said, okYear: guideCtx.year }));
    """)
    assert out["lowEnd"] == [2000, 1] and out["highEnd"] == [2100, 12] and out["inside"] == [2100, 11]
    assert out["typed"] == {"said": [["Rok musí byť 2000 až 2100.", True]], "year": 2100, "field": "2100"}
    assert out["ok"] == [] and out["okYear"] == 2030


def test_arrows_are_aria_disabled_at_the_ends():   # round 3 G3: was `disabled` (dropped the focus)
    assert re.search(r'setAriaDisabled\(ctx_prev, guideCtx\.year === 2000 && guideCtx\.month === 1\);\s*setAriaDisabled\(ctx_next, guideCtx\.year === 2100 && guideCtx\.month === 12\);', SCRIPT)
    assert ".disabled" not in SCRIPT[SCRIPT.index("setAriaDisabled(ctx_prev"):][:200]


@needs_node
def test_a_stale_last_button_is_not_given_the_focus_back():
    out = run_node(CARD_STUBS + "login_view.classList.contains = () => true;\n", CARD_FUNCS + ["focusPageHeading"], """
      const save = mkEl("t_save"); document.activeElement = document.body; document.querySelector = () => null;
      auth.lastButton = save; auth.lastButtonAt = Date.now() - 60000; showLoginCard({}); const stale = auth.returnFocus;
      hideLoginCard(); auth.returnFocus = null;
      auth.lastButtonAt = Date.now() - 2000; showLoginCard({}); const fresh = auth.returnFocus && auth.returnFocus.id;
      console.log(JSON.stringify({ stale, fresh }));
    """)
    assert out == {"stale": None, "fresh": "t_save"}, out


# ---------------------------------------------------------------- V11: keyboard focus after login, forced change, user delete and a 401 from a dialog

@needs_node
def test_login_from_the_card_focuses_the_page_heading_only_when_the_card_was_open_and_nothing_is_to_go_back_to():
    out = run_node(CARD_STUBS + """
let cardOpen = true; login_view.classList.contains = () => cardOpen;
const heading = mkEl("page_title"); document.querySelector = () => heading;
const change_current_ = null;
""", CARD_FUNCS + ["focusPageHeading"], """
      const rows = {};
      auth.returnFocus = null; focusLog.length = 0; hideLoginCard(); rows.first = { focus: focusLog.slice(), tabindex: heading.attrs.tabindex };
      cardOpen = false; focusLog.length = 0; hideLoginCard(); rows.noCard = focusLog.slice();           // a page start with a valid session: no card was open, nothing is stolen
      cardOpen = true; auth.returnFocus = mkEl("saveBtn"); focusLog.length = 0; hideLoginCard(); rows.back = focusLog.slice();   // a re-login goes back to the button
      console.log(JSON.stringify(rows));
    """)
    assert out == {"first": {"focus": ["page_title"], "tabindex": "-1"}, "noCard": [], "back": ["saveBtn"]}, out


@needs_node
def test_a_button_that_was_disabled_by_its_request_still_gets_the_focus_back_after_a_401():
    out = run_node(CARD_STUBS + "login_view.classList.contains = () => true;\n", CARD_FUNCS + ["focusPageHeading"], """
      const save = mkEl("t_save"), inCard = mkEl("login_submit"); login_view.children.push(inCard);
      document.activeElement = document.body;                  // the disabled button lost the focus
      auth.lastButton = save; auth.lastButtonAt = Date.now(); showLoginCard({ expired: true }); const held = auth.returnFocus && auth.returnFocus.id;
      hideLoginCard(); auth.returnFocus = null;
      auth.lastButton = inCard; auth.lastButtonAt = Date.now(); document.activeElement = document.body; showLoginCard({}); const fromCard = auth.returnFocus;
      console.log(JSON.stringify({ held, fromCard }));
    """)
    assert out == {"held": "t_save", "fromCard": None}, out


def test_forced_change_and_user_delete_hand_the_focus_on():
    change = SCRIPT[SCRIPT.index("async function submitForcedChange"):]
    change = change[:change.index("\n      }\n")]
    assert change.rstrip().endswith('announce("Heslo bolo zmenené.");')
    action = SCRIPT[SCRIPT.index("async function userAction"):]
    action = action[:action.index("function fillGeneratedPassword")]
    assert "users_add.focus()" in action and action.index("await loadUsers();") < action.index("users_add.focus()")
    assert HTML.count('<h2 class="page-title" tabindex="-1">') == HTML.count('class="page-title"') >= 1


# ---------------------------------------------------------------- round 3 G2: the "role changed" suppression lasts for one action only

def test_the_next_click_resets_the_role_changed_flag():
    m = re.search(r'document\.addEventListener\("click", event => \{.*?auth\.roleChanged = false;', SCRIPT, re.S)
    assert m, "the click listener must clear auth.roleChanged"


@needs_node
def test_a_second_admin_only_403_after_a_new_action_shows_its_normal_line():
    out = run_node(ROLE_STUBS, ROLE_FUNCS, """
      auth.session = { name: "anna", role: "admin" };
      try { await callApi("/users", "POST", { name: "x" }); } catch (e) { showError(e); }           // role change found, line "Tvoja rola sa zmenila."
      said.length = 0;
      auth.roleChanged = false;                                                                      // what the click listener does at the next action
      auth.session = { name: "anna", role: "admin" };                                               // (the stub session is still admin-like for the check)
      sessionNow = { name: "anna", role: "admin" };                                                  // nothing changes this time
      try { await callApi("/users", "POST", { name: "y" }); } catch (e) { showError(e); }
      console.log(JSON.stringify({ said }));
    """)
    assert out["said"] == [["Chyba 403: Na túto akciu treba oprávnenie správcu.", True]], out


# ---------------------------------------------------------------- round 3 G5: a finished request always leaves the login button usable

@needs_node
def test_network_error_and_busy_answer_during_a_countdown_clear_aria_disabled():
    from test_ui_auth080 import LOGIN_STUBS, LOGIN_FUNCS
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "x";
      reply = { status: 429, body: { detail: "Prihlásenie je dočasne zamknuté, skús o 30 s.", retry_after: 30 } };
      await submitLogin({ preventDefault() {} });
      const rows = { countdown: login_submit.getAttribute("aria-disabled") };
      reply = null;                                                       // the request fails (network error)
      await submitLogin({ preventDefault() {} });
      rows.network = { aria: login_submit.getAttribute("aria-disabled"), busy: login_submit.getAttribute("aria-busy"), wait: auth.wait !== null };
      reply = { status: 429, body: { detail: "Server je zaneprázdnený, skús to za chvíľu.", retry_after: 2, busy: true } };
      await submitLogin({ preventDefault() {} });
      rows.busyAnswer = { aria: login_submit.getAttribute("aria-disabled"), err: login_error.textContent };
      console.log(JSON.stringify(rows));
    """)
    assert out["countdown"] is None
    assert out["network"] == {"aria": None, "busy": None, "wait": True}   # the countdown stays informational
    assert out["busyAnswer"]["aria"] is None and "zaneprázdnený" in out["busyAnswer"]["err"]


# ---------------------------------------------------------------- round 3 G6: the chip is capped for any name (real browser: 5, 18 and 33 characters all give a 78 px header at 1440)

def test_chip_is_capped_and_keeps_the_full_name_for_the_mouse_and_screen_readers():
    css = HTML[HTML.index("<style>"):HTML.index("</style>")]
    assert re.search(r"\.user-menu summary \{[^}]*max-width: 150px;", css)
    assert re.search(r"\.chip-name \{[^}]*max-width: 84px; overflow: hidden; text-overflow: ellipsis", css)
    assert 'user_chip.setAttribute("aria-label", `Účet: ${shown} (${roleLabel(session)})`)' in SCRIPT


# ---------------------------------------------------------------- round 3 G9: single plan delete says it plainly, also after the reload

@needs_node
def test_single_plan_delete_status_names_trips_and_refuels_and_survives_the_reload():
    out = run_node("""
let line = ""; const calls = [];
function confirm() { return true; } function show(t) { line = typeof t === "string" ? t : "Záznam #4 bol zmazaný."; } function showError(e) { line = "CHYBA"; }
function clearStatus() { line = ""; }
async function callApi(path, method) { calls.push(method + " " + path); return { message: "Záznam #4 bol zmazaný." }; }
async function loadMonthPlans() { clearStatus(); } async function loadTripsFiltered() { clearStatus(); } function clearRefuelsView() {}
""", ["deletePlan"], """
      await deletePlan(4);
      console.log(JSON.stringify({ line, calls }));
    """)
    assert out == {"line": "Plán bol zmazaný (aj s jazdami a tankovaniami).", "calls": ["DELETE /month-plans/4"]}, out


# ---------------------------------------------------------------- round 3 G10: naive server datetimes are UTC

@needs_node
def test_last_login_time_is_shown_in_local_time_from_a_naive_utc_string():
    import os, subprocess, shutil, json as _json
    from ui_helpers import extract_function
    code = extract_function(SCRIPT, "parseServerTime") + "\n" + extract_function(SCRIPT, "formatLoginTime") + """
console.log(JSON.stringify({ winter: formatLoginTime("2026-12-15T18:24:58"), summer: formatLoginTime("2026-07-01T10:00:00.123456"), withZ: formatLoginTime("2026-12-15T18:24:58Z"),
  offset: formatLoginTime("2026-12-15T18:24:58+02:00"), never: formatLoginTime(null), junk: formatLoginTime("xyz"), space: formatLoginTime("2026-12-15 18:24:58") }));
"""
    res = subprocess.run([shutil.which("node"), "-e", code], capture_output=True, text=True, env={**os.environ, "TZ": "Europe/Bratislava"})
    assert res.returncode == 0, res.stderr
    out = _json.loads(res.stdout)
    assert out == {"winter": "15.12.2026 19:24", "summer": "01.07.2026 12:00", "withZ": "15.12.2026 19:24", "offset": "15.12.2026 17:24", "never": "nikdy", "junk": "xyz", "space": "15.12.2026 19:24"}, out


# ---------------------------------------------------------------- round 3b T4: parseServerTime for Safari and Firefox

@needs_node
def test_parse_server_time_normalises_space_offset_and_long_fractions():
    import os, subprocess, shutil, json as _json
    from ui_helpers import extract_function
    # V8 is lenient; Safari and Firefox are not: this Date refuses a space and more than 3 fraction digits in ISO-like strings
    strict = """
const NativeDate = Date;
globalThis.Date = class extends NativeDate {
  constructor(...a) {
    if (typeof a[0] === "string" && /^\\d{4}-\\d{2}-\\d{2}/.test(a[0]) && (/^\\d{4}-\\d{2}-\\d{2} /.test(a[0]) || /\\.\\d{4,}/.test(a[0]))) a = ["invalid"];
    super(...a);
  }
};
"""
    code = strict + extract_function(SCRIPT, "parseServerTime") + "\n" + extract_function(SCRIPT, "formatLoginTime") + """
const cases = { micro: "2026-12-15T18:24:58.159364", spaceOffset: "2026-12-15 18:24:58+00:00", z: "2026-12-15T18:24:58Z", plus1: "2026-12-15T18:24:58+01:00",
  summer: "2026-07-01T10:00:00", nul: null, junk: "xyz", spaceMicroOffset: "2026-12-15 18:24:58.159364+00:00" };
const out = {};
for (const [k, v] of Object.entries(cases)) out[k] = formatLoginTime(v);
console.log(JSON.stringify(out));
"""
    res = subprocess.run([shutil.which("node"), "-e", code], capture_output=True, text=True, env={**os.environ, "TZ": "Europe/Bratislava"})
    assert res.returncode == 0, res.stderr
    assert _json.loads(res.stdout) == {"micro": "15.12.2026 19:24", "spaceOffset": "15.12.2026 19:24", "z": "15.12.2026 19:24", "plus1": "15.12.2026 18:24",
        "summer": "01.07.2026 12:00", "nul": "nikdy", "junk": "xyz", "spaceMicroOffset": "15.12.2026 19:24"}, res.stdout
