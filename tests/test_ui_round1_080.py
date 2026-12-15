"""0.8.0 page correction round 1 (reviews of the integrated branch): behaviour tests under node, written red first."""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, extract_function, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()


# ---------------------------------------------------------------- 1: the restore text follows the selection

RESTORE_STUBS = """
const els = { backup_replace: { checked: false }, backup_restore_line: { textContent: "", classList: { toggle() {} } }, backup_import_file: { files: [{}] } };
let selected = [];
let confirmText = null, posted = null;
const document = { activeElement: null, getElementById: id => els[id] || null };
const backup_replace = els.backup_replace, backup_restore_line = els.backup_restore_line;
function getSelectedBackupSections() { return selected; }
function confirm(t) { confirmText = t; return false; }
function showError() {}
"""
ALL8 = ["settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays"]


def _restore(replace, sections):
    scenario = f"""
    backup_replace.checked = {json.dumps(replace)}; selected = {json.dumps(sections)};
    updateRestoreLine();
    await importBackupJson();
    console.log(JSON.stringify({{line: backup_restore_line.textContent, confirm: confirmText}}));"""
    return run_node(RESTORE_STUBS, ["restoreModeInfo", "updateRestoreLine", "importBackupJson"], scenario)


@needs_node
def test_restore_line_and_confirm_name_the_mode_of_the_current_selection():
    off = _restore(False, ALL8[:3])
    assert "zlúč" in off["line"].lower() and "bez mazania" in off["line"] and "Úplná obnova" not in off["line"], off
    assert "bez mazania" in off["confirm"], off
    part = _restore(True, ALL8[:5])
    assert "Nahradia sa jazdy a tankovania" in part["line"] and "ostatné sekcie sa zlúčia" in part["line"] and "Úplná obnova" not in part["line"], part
    assert "nahradia" in part["confirm"] and "zlúčia" in part["confirm"], part
    full = _restore(True, ALL8)
    assert full["line"].startswith("Úplná obnova: celá databáza sa nahradí obsahom súboru"), full
    assert "zlúč" not in full["line"].lower(), full
    assert "úplná obnova" in full["confirm"].lower() and "nahraden" in full["confirm"], full


def test_restore_line_exists_and_label_makes_no_static_promise():
    assert 'id="backup_restore_line"' in HTML and 'aria-live="polite"' in re.search(r'<p[^>]*id="backup_restore_line"[^>]*>', HTML).group(0)
    label = re.search(r'<label>\s*<input id="backup_replace"[^>]*/>\s*([^<]*)</label>', HTML).group(1)
    assert "len zlúčia" not in label
    assert re.search(r'addEventListener\("change"[^\n]*\n[^\n]*\n[^\n]*backup_replace[^\n]*backup_sections_import[^\n]*updateRestoreLine', SCRIPT)


# ---------------------------------------------------------------- 2: downloads through apiFetch + blob

DL_STUBS = """
const events = []; let reply = null, shownErrors = [], gate = null, downloadRunning = false;
const sel = { button: null };
const anchor = { href: "", download: "", click() { events.push("click:" + this.download + ":" + this.href); }, remove() { events.push("anchor-removed"); }, style: {} };
const document = { activeElement: null, body: { appendChild() {} }, createElement: tag => anchor, querySelector: s => sel.button };
const URL = { createObjectURL: b => { events.push("url:" + b.size); return "blob:x"; }, revokeObjectURL: u => events.push("revoked") };
let timers = [], timerDelays = []; const setTimeout = (fn, ms) => { timers.push(fn); timerDelays.push(ms); return 1; };
async function apiFetch(path) { events.push("fetch:" + path); if (gate) await gate; if (reply === "throw") throw Object.assign(new Error("Spojenie so serverom zlyhalo."), { network: true }); return reply; }
function readApiPayload(res) { return res.text().then(t => { try { return JSON.parse(t); } catch (_) { return t; } }); }
function apiErrorText(status, payload) { return `E${status}:` + (payload && payload.detail || payload); }
function apiFailure(status, payload) { const e = new Error(apiErrorText(status, payload)); e.status = status; return e; }
function showError(e) { shownErrors.push(e && e.message || String(e)); }
const action_status = { textContent: "" }; const statuses = [];
function announce(t) { action_status.textContent = t; statuses.push(t); }
function mk(status, body, cd) { return { ok: status < 400, status, headers: { get: n => (n.toLowerCase() === "content-disposition" ? cd : null) }, blob: async () => ({ size: body.length }), text: async () => body }; }
"""
DL_FUNCS = ["downloadFileName", "downloadBusy", "openDownload"]


@needs_node
def test_download_200_reads_the_blob_and_clicks_a_link_with_the_server_file_name():
    out = run_node(DL_STUBS, DL_FUNCS, """
      reply = mk(200, "abcdef", 'attachment; filename="jazdy_2026-03.csv"');
      await openDownload("/month-plans/3/trips.csv?mode=all");
      const first = events.splice(0); const t1 = timers.length; timers.forEach(f => f());
      reply = mk(200, "xyz", "attachment; filename*=UTF-8''J%C3%A1zdy%20marec.xlsx");
      await openDownload("/trips.xlsx?a=1"); const second = events.splice(0);
      reply = mk(200, "xyz", null);
      await openDownload("/backup/export?sections=trips"); const third = events.splice(0);
      console.log(JSON.stringify({ first, second, third, errors: shownErrors, t1 }));
    """)
    assert out["first"][:3] == ["fetch:/month-plans/3/trips.csv?mode=all", "url:6", "click:jazdy_2026-03.csv:blob:x"], out
    assert out["t1"] == 1 and "revoked" in out["first"] + ["revoked"]
    assert "click:Jázdy marec.xlsx:blob:x" in out["second"], out["second"]
    assert any(e.startswith("click:") and ":blob:x" in e and e.split(":")[1] for e in out["third"]), out["third"]  # a fallback name from the url
    assert out["errors"] == []


@needs_node
def test_download_revokes_the_object_url_after_a_tick():
    out = run_node(DL_STUBS, DL_FUNCS, """
      reply = mk(200, "abc", 'attachment; filename="a.csv"');
      await openDownload("/a.csv"); const before = events.slice(); timers.forEach(f => f());
      console.log(JSON.stringify({ before, after: events.slice(), delay: timerDelays[0] }));
    """)
    assert "revoked" not in out["before"] and out["after"][-1] == "revoked"
    assert 30000 <= out["delay"] <= 60000, out["delay"]   # round 2 R2: Safari on iPhone/iPad needs the blob for a while after the click


@needs_node
def test_download_errors_are_slovak_lines_and_never_open_anything():
    out = run_node(DL_STUBS, DL_FUNCS, """
      const res = {};
      for (const [k, r] of [["401", mk(401, '{"detail":"Treba sa prihlásiť."}')], ["404", mk(404, '{"detail":"Plán sa nenašiel."}')], ["422", mk(422, '{"detail":"Zlý rok."}')], ["empty", mk(200, "", 'attachment; filename="a.csv"')], ["throw", "throw"]]) {
        reply = r; events.length = 0; shownErrors.length = 0;
        await openDownload("/x.csv");
        res[k] = { clicked: events.some(e => e.startsWith("click:")), errors: shownErrors.slice() };
      }
      console.log(JSON.stringify(res));
    """)
    for k in ("401", "404", "422", "empty", "throw"):
        assert out[k]["clicked"] is False, k
    assert out["404"]["errors"] == ["E404:Plán sa nenašiel."] and out["422"]["errors"] == ["E422:Zlý rok."]
    assert out["401"]["errors"] == [] or out["401"]["errors"] == ["E401:Treba sa prihlásiť."]  # showError itself is silent on 401 (status on the error)
    assert len(out["empty"]["errors"]) == 1 and "prázdny" in out["empty"]["errors"][0]
    assert len(out["throw"]["errors"]) == 1


@needs_node
def test_download_in_flight_guard_and_button_state():
    out = run_node(DL_STUBS, DL_FUNCS, """
      const btn = { disabled: false, textContent: "Exportovať", isConnected: true, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } };
      sel.button = btn;
      let release; gate = new Promise(r => { release = r; });
      reply = mk(200, "ab", 'attachment; filename="a.csv"');
      const p1 = openDownload("/a.csv", { currentTarget: btn });
      const p2 = openDownload("/a.csv", { currentTarget: btn });
      const during = { disabled: btn.disabled === false && btn.attrs["aria-disabled"] === "true", text: btn.textContent, fetches: events.filter(e => e.startsWith("fetch:")).length };
      release(); await p1; await p2;
      console.log(JSON.stringify({ during, after: { disabled: btn.disabled || "aria-disabled" in btn.attrs, text: btn.textContent }, fetches: events.filter(e => e.startsWith("fetch:")).length }));
    """)
    # round 2 R8: the busy state is aria-disabled (the real `disabled` stays false), so the button keeps the focus the login card gives back
    assert out["during"] == {"disabled": True, "text": "Sťahujem…", "fetches": 1}, out
    assert out["after"] == {"disabled": False, "text": "Exportovať"} and out["fetches"] == 1


@needs_node
def test_download_busy_state_goes_to_the_clicked_button_and_a_dropped_click_says_so():
    # round 2 R1: the Export menu buttons are not found by an onclick prefix; the clicked button (event.currentTarget) is the busy one
    out = run_node(DL_STUBS, DL_FUNCS, """
      const menuBtn = { disabled: false, textContent: "Report (CSV)", isConnected: true, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } };
      const hidden = { disabled: false, textContent: "Report (CSV)", attrs: {}, setAttribute() {}, removeAttribute() {} };
      sel.button = hidden;                       // the old lookup would have found this one (the settings card)
      let release; gate = new Promise(r => { release = r; });
      reply = mk(200, "ab", 'attachment; filename="a.csv"');
      const p1 = openDownload("/a.csv", { currentTarget: menuBtn });
      const during = { menu: menuBtn.textContent, hidden: hidden.textContent, status: action_status.textContent };
      statuses.length = 0;
      const p2 = openDownload("/a.csv", { currentTarget: menuBtn });
      const dropped = statuses.slice();
      release(); await p1; await p2;
      console.log(JSON.stringify({ during, dropped, after: menuBtn.textContent, hiddenAfter: hidden.textContent, end: action_status.textContent }));
    """)
    assert out["during"] == {"menu": "Sťahujem…", "hidden": "Report (CSV)", "status": "Sťahujem…"}, out
    assert out["dropped"] == ["Sťahujem…"] and out["after"] == "Report (CSV)" and out["hiddenAfter"] == "Report (CSV)"
    assert out["end"] == "Sťahovanie sa spustilo."   # round 3 G4: was "Súbor je stiahnutý." (announced before the browser confirmed anything)


def test_every_download_button_passes_its_click_event():
    names = re.findall(r'onclick="(?:closeExportMenu\(\); )?(download\w+)\((\w*)\)"', HTML)
    assert len(names) >= 11 and all(arg == "event" for _, arg in names), names


def test_no_window_open_and_no_session_precheck_remain():
    assert "window.open(" not in SCRIPT and "function sessionState" not in SCRIPT


# ---------------------------------------------------------------- 4: the admin hiding must fail closed (no :has() in the rules that hide admin-only things)

STYLE = HTML[HTML.index("<style>"):HTML.index("</style>")]


def _rules(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return re.findall(r"([^{}]+)\{([^{}]*)\}", css)


def test_no_rule_that_hides_for_the_role_contains_has():
    hiding = [(sel, body) for sel, body in _rules(STYLE) if 'data-role="admin"' in sel]
    assert hiding, "no role rules found"
    for sel, body in hiding:
        assert ":has(" not in sel, sel
    # the .admin-only selector stands in a rule with nothing else that a browser could fail to parse
    admin_rule = next(sel for sel, body in hiding if ".admin-only" in sel)
    assert ":has(" not in admin_rule


def test_former_has_targets_are_hidden_through_a_class():
    assert re.search(r'<div class="card card-wide admin-only">\s*<h2>Záloha a obnova</h2>', HTML)


@needs_node
def test_selection_columns_of_vehicles_and_drivers_carry_admin_only_other_lists_do_not():
    stubs = """
const selectedIds = { vehicles: new Set(), drivers: new Set(), trips: new Set() };
const esc = s => String(s); const tripColumnLabel = c => c; const formatDateSk = d => d; const formatGeneratedPill = () => ""; const formatPrivatePill = () => ""; const formatFuelEstimate = () => "";
const formatNumberSk = n => String(n);
"""
    out = run_node(stubs, ["tableHtml"], """
      const res = {};
      for (const key of ["vehicles", "drivers", "trips"]) {
        const html = tableHtml(["id"], [{ id: 1 }], null, key);
        res[key] = { th: /<th class='sel-col[^']*'/.exec(html)[0], td: /<td[^>]*><input type='checkbox'[^>]*data-entity/.exec(html)[0].startsWith("<td class='admin-only'") };
      }
      console.log(JSON.stringify(res));
    """)
    assert "admin-only" in out["vehicles"]["th"] and out["vehicles"]["td"]
    assert "admin-only" in out["drivers"]["th"] and out["drivers"]["td"]
    assert "admin-only" not in out["trips"]["th"] and not out["trips"]["td"]


# ---------------------------------------------------------------- 5: an action lost to an expired session is announced after the re-login

ENTER = """
const log = []; const said = [];
const document = { body: { setAttribute() {} }, querySelectorAll: () => [] };
const location = { reload() { log.push("reload"); } };
function applySession(s) {} function renderAccount(s) {}
function showLoginCard(o) { log.push("card:" + JSON.stringify(o)); } function hideLoginCard() { log.push("hide"); }
async function bootstrap() {} async function loadUsers() {} function showError(e) { log.push("error:" + e); }
function announce(text, isError, sticky) { said.push([text, Boolean(isError), Boolean(sticky)]); }
"""


@needs_node
def test_login_after_an_expiry_says_once_that_the_last_action_was_not_saved():
    out = run_node(ENTER, ["auth", "onAuthLost", "enterApp"], """
      await enterApp({ name: "anna", role: "user", must_change_password: false });   // the page is up
      const quiet = said.length;
      onAuthLost();                                                                   // a button action got 401
      await enterApp({ name: "anna", role: "user", must_change_password: false });   // the re-login
      const after = said.splice(0);
      await enterApp({ name: "anna", role: "user", must_change_password: false });   // a later enterApp says nothing again
      console.log(JSON.stringify({ quiet, after, again: said.length }));
    """)
    assert out["quiet"] == 0 and out["again"] == 0
    assert out["after"] == [["Prihlásil si sa. Možno sa posledná akcia neuložila, skontroluj a zopakuj.", False, True]]


@needs_node
def test_first_login_of_a_page_load_says_nothing_about_a_lost_action():
    out = run_node(ENTER, ["auth", "onAuthLost", "enterApp"], """
      onAuthLost();                                                                   // startPage got 401: the card of a fresh page
      await enterApp({ name: "anna", role: "user", must_change_password: false });
      console.log(JSON.stringify({ said }));
    """)
    assert out["said"] == []


# ---------------------------------------------------------------- 6: a 401 in a password form leaves the login card alone

def _dom_stubs():
    from test_ui_auth080 import DOM
    return DOM + """
for (const id of ["account_current", "account_new", "account_repeat", "account_error", "account_submit", "account_info", "account_name"]) { dom[id] = new El(id); globalThis[id] = dom[id]; }
const sent = [];
async function fetch(path, cfg) { sent.push(path); return { ok: false, status: 401, headers: { get: () => null }, text: async () => JSON.stringify({ detail: "Treba sa prihlásiť." }) }; }
function showLoginCard(o) { auth.prompting = true; auth.mode = "login"; focusLog.push("login_password"); }
async function enterApp() { sent.push("enterApp"); }
"""


PW_FUNCS = ["auth", "readApiPayload", "apiFetch", "onAuthLost", "changeOwnPassword", "lockAfterWait", "clearPasswordFields"]


@needs_node
def test_forced_change_with_401_clears_the_fields_and_keeps_the_focus_on_the_login_card():
    out = run_node(_dom_stubs(), PW_FUNCS + ["submitForcedChange"], """
      auth.session = { name: "anna", role: "user", must_change_password: true }; auth.mode = "change"; auth.prompting = true;
      change_current.value = "old-password-1"; change_new.value = "n".repeat(16); change_repeat.value = "n".repeat(16);
      account_current.value = "x"; focusLog.length = 0;
      await submitForcedChange({ preventDefault() {} });
      console.log(JSON.stringify({ fields: [change_current.value, change_new.value, change_repeat.value, account_current.value], err: change_error.textContent, focus: focusLog.slice(), entered: sent.includes("enterApp"), busy: auth.busy }));
    """)
    assert out == {"fields": ["", "", "", ""], "err": "", "focus": ["login_password"], "entered": False, "busy": False}, out


@needs_node
def test_account_form_with_401_clears_the_fields_and_does_not_take_the_focus():
    out = run_node(_dom_stubs(), PW_FUNCS + ["submitAccountPassword"], """
      auth.session = { name: "anna", role: "user" };
      account_current.value = "old-password-1"; account_new.value = "n".repeat(16); account_repeat.value = "n".repeat(16);
      focusLog.length = 0;
      await submitAccountPassword({ preventDefault() {} });
      console.log(JSON.stringify({ fields: [account_current.value, account_new.value, account_repeat.value], err: account_error.textContent, focus: focusLog.slice(), busy: auth.busy }));
    """)
    assert out == {"fields": ["", "", ""], "err": "", "focus": ["login_password"], "busy": False}, out


# ---------------------------------------------------------------- 7: closing the user dialog while a create/reset is in flight

def _dialog_stubs():
    from test_ui_auth080 import DIALOG_STUBS
    return DIALOG_STUBS.replace("async function callApi(path, method, body) { calls.push([method, path, body]);", "let gate = null; async function callApi(path, method, body) { calls.push([method, path, body]); if (gate) await gate;") + """
const modals = []; function closeModalById(id) { modals.push("close:" + id); } function openModalById(id, f) { modals.push("open:" + id); }
function generatePassword() { return "Vygenerovane-Heslo-1"; }
for (const id of ["modal_user", "user_fields_new"]) { if (!dom[id]) { dom[id] = new El(id); globalThis[id] = dom[id]; } }
"""


USER_FUNCS = ["esc", "escapeAttr", "submitUserDialog", "showUserResult", "openUserDialog", "closeUserDialog", "fillGeneratedPassword"]


@needs_node
def test_answer_after_the_dialog_was_closed_does_not_restore_the_password_or_take_the_focus():
    out = run_node(_dialog_stubs(), USER_FUNCS, """
      openUserDialog("create", null);
      u_name.value = "anna"; u_password.value = "Abcdefghjkmnpqrs";
      let release; gate = new Promise(r => { release = r; });
      const p = submitUserDialog({ preventDefault() {} });
      closeUserDialog();
      focusLog.length = 0;
      release(); await p;
      console.log(JSON.stringify({ pw: user_result_pw.textContent, input: u_password.value, resultHidden: user_result.cls.has("is-hidden"), focus: focusLog.slice(), shown: dom.shown, loaded: usersLoaded }));
    """)
    assert out["pw"] == "" and out["input"] == "" and out["resultHidden"] is True and out["focus"] == [], out
    assert out["loaded"] == 1 and "anna" in out["shown"][0] and "zavrel" in out["shown"][0] and not out["shown"][1], out


@needs_node
def test_answer_of_an_old_request_does_not_touch_a_dialog_opened_again():
    out = run_node(_dialog_stubs(), USER_FUNCS, """
      openUserDialog("create", null);
      u_name.value = "anna"; u_password.value = "Abcdefghjkmnpqrs";
      let release; gate = new Promise(r => { release = r; });
      const p = submitUserDialog({ preventDefault() {} });
      closeUserDialog(); openUserDialog("create", null);
      u_name.value = "ben";
      focusLog.length = 0;
      release(); await p;
      console.log(JSON.stringify({ pw: user_result_pw.textContent, resultHidden: user_result.cls.has("is-hidden"), formHidden: user_form.cls.has("is-hidden"), focus: focusLog.slice(), name: u_name.value, busy: userDialog.busy }));
    """)
    assert out == {"pw": "", "resultHidden": True, "formHidden": False, "focus": [], "name": "ben", "busy": False}, out


@needs_node
def test_open_and_close_both_wipe_the_password_fields():
    out = run_node(_dialog_stubs(), USER_FUNCS, """
      user_result_pw.textContent = "Stare-Heslo-123456"; u_password.value = "Stare-Heslo-123456";
      openUserDialog("create", null);
      const afterOpen = { shown: user_result_pw.textContent, input: u_password.value };
      u_password.value = "x"; user_result_pw.textContent = "y"; closeUserDialog();
      console.log(JSON.stringify({ afterOpen, afterClose: { shown: user_result_pw.textContent, input: u_password.value } }));
    """)
    assert out["afterOpen"]["shown"] == "" and out["afterOpen"]["input"] == "Vygenerovane-Heslo-1"   # the field holds the freshly generated suggestion, never an old password
    assert out["afterClose"] == {"shown": "", "input": ""}


# ---------------------------------------------------------------- 8: a failed refuel refresh after the restore is said, and the table is cleared

IMPORT_STUBS = """
const log = [];
const els = { backup_replace: { checked: false }, backup_import_file: { files: [{}] } };
const document = { activeElement: null, getElementById: id => els[id] || null };
const backup_replace = els.backup_replace;
let refuelFails = null;
function getSelectedBackupSections() { return ["settings", "drivers"]; }
function confirm() { return true; }
class FormData { append() {} }
async function apiFetch() { return { ok: true, status: 200, text: async () => JSON.stringify({ imported: true }) }; }
async function readApiPayload(res) { return JSON.parse(await res.text()); }
function apiFailure() { return new Error("x"); }
function show() { log.push("show"); } function showError(e) { log.push("error:" + (e && e.message || e)); }
const loaders = ["loadSettings", "loadVehicles", "loadDrivers", "loadCustomers", "loadMonthPlans", "loadVehicleConsumptionSummary", "loadHolidays", "loadTripsFiltered"];
for (const n of loaders) globalThis[n] = async () => {};
async function loadRefuelsByMonth() { if (refuelFails) throw new Error(refuelFails); log.push("refuels-ok"); }
function clearRefuelsView() { log.push("refuels-cleared"); }
"""


@needs_node
def test_restore_with_a_failed_refuel_refresh_clears_the_table_and_says_so():
    out = run_node(IMPORT_STUBS, ["restoreModeInfo", "importBackupJson"], """
      refuelFails = "Chyba 500: Server vrátil chybu, skús to znova.";
      await importBackupJson();
      console.log(JSON.stringify({ log }));
    """)
    assert "refuels-cleared" in out["log"]
    errors = [e for e in out["log"] if e.startswith("error:")]
    assert len(errors) == 1 and "tankovania" in errors[0] and "Server vrátil chybu" in errors[0], out


@needs_node
def test_restore_with_a_good_refuel_refresh_stays_quiet():
    out = run_node(IMPORT_STUBS, ["restoreModeInfo", "importBackupJson"], """
      await importBackupJson();
      console.log(JSON.stringify({ log }));
    """)
    assert out["log"] == ["show", "refuels-ok"], out


# ---------------------------------------------------------------- 9, 10, 11: focus back, role change on re-login, accessible name per mode

def _login_stubs():
    from test_ui_auth080 import DOM
    return DOM + """
let waitStopped = 0; function stopLoginWait() { waitStopped += 1; } function fillLoginVersion() {}
const opener = { id: "opener", isConnected: true, focus() { focusLog.push("opener"); } };
"""


LOGIN_FUNCS = ["auth", "setLoginMode", "showLoginCard", "hideLoginCard"]


@needs_node
def test_focus_returns_to_the_element_that_had_it_before_the_login_card():
    out = run_node(_login_stubs(), LOGIN_FUNCS, """
      document.activeElement = opener;
      showLoginCard({ expired: true });
      document.activeElement = login_password;
      showLoginCard({ mustChange: true });                  // a second show (another mode) must not replace what is remembered
      focusLog.length = 0;
      hideLoginCard();
      const back = focusLog.slice();
      opener.isConnected = false; document.activeElement = opener; showLoginCard({}); focusLog.length = 0; hideLoginCard();
      const gone = focusLog.slice();
      document.activeElement = null; showLoginCard({}); focusLog.length = 0; hideLoginCard();
      console.log(JSON.stringify({ back, gone, none: focusLog.slice() }));
    """)
    assert out == {"back": ["opener"], "gone": [], "none": []}, out


ENTER_ROLE = ENTER


@needs_node
def test_a_changed_role_on_re_login_reloads_the_page():
    out = run_node(ENTER_ROLE, ["auth", "enterApp"], """
      await enterApp({ name: "anna", role: "user", must_change_password: false });
      log.length = 0;
      await enterApp({ name: "anna", role: "user", must_change_password: false });
      const same = log.splice(0);
      await enterApp({ name: "anna", role: "admin", must_change_password: false });
      console.log(JSON.stringify({ same, changed: log.slice() }));
    """)
    assert "reload" not in out["same"] and out["changed"] == ["reload"], out


def test_each_mode_has_a_heading_with_an_id_and_the_card_label_follows_the_mode():
    for hid in ("login_title", "change_title", "error_title"):
        assert re.search(rf'<h2 id="{hid}">', HTML), hid


@needs_node
def test_card_accessible_name_points_to_the_heading_of_the_current_mode():
    out = run_node("const login_card = { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };", ["auth", "setLoginMode"], """
      const seen = {};
      for (const m of ["login", "change", "error"]) { setLoginMode(m); seen[m] = login_card.attrs["aria-labelledby"]; }
      console.log(JSON.stringify(seen));
    """)
    assert out == {"login": "login_title", "change": "change_title", "error": "error_title"}


# ---------------------------------------------------------------- 12, 13: password manager, footer escaping

def test_generated_password_field_is_not_offered_to_password_managers():
    tag = re.search(r'<input id="u_password"[^>]*>', HTML).group(0)
    assert 'autocomplete="off"' in tag and 'data-lpignore="true"' in tag and "data-1p-ignore" in tag and "new-password" not in tag


@needs_node
def test_footer_line_escapes_version_and_contacts():
    out = run_node("const footer_brand = { innerHTML: '' }, settings_release_info = { textContent: '' };\nlet metaCache = { version: '<img src=x onerror=1>', contacts: ['a@b.sk', '<b>x</b>'] };",
                   ["escapeAttr", "esc", "applyMeta"], "applyMeta(); console.log(JSON.stringify({ html: footer_brand.innerHTML, info: settings_release_info.textContent }));")
    assert "<img" not in out["html"] and "<b>x" not in out["html"] and "&lt;img" in out["html"] and "&lt;b&gt;x" in out["html"], out
    assert out["html"].startswith("made by <strong>meotar</strong>")
    assert "<img" in out["info"]   # textContent: shown as text, needs no escape


def test_every_interpolation_of_the_footer_line_is_escaped_no_exception():
    code = extract_function(SCRIPT, "applyMeta")
    line = next(l for l in code.splitlines() if "footer_brand.innerHTML" in l)
    exprs = re.findall(r"\$\{([^}]*)\}", line)
    assert exprs and all(e.startswith("esc(") for e in exprs), exprs


# ---------------------------------------------------------------- found in the browser run: the status bar covered the user menu

def test_header_stacks_above_the_sticky_status_bar_so_the_user_menu_stays_clickable():
    def z(selector):
        rule = re.search(rf"(?m)^\s*{re.escape(selector)}\s*\{{([^}}]*)\}}", STYLE).group(1)
        return int(re.search(r"z-index:\s*(\d+)", rule).group(1)), "position" in rule
    top_stack, _ = z(".top-stack")
    nav, positioned = z(".topnav")
    assert positioned and nav > top_stack, (nav, top_stack)
