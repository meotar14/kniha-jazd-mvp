"""0.8.0 page: one apiFetch wrapper (P1), session start, login card, user chip, users and account cards, guarded downloads, Sviatky scroll.

Node/static checks like the other test_ui_* files: functions are cut out of the page by name and run with stubs; nothing renders the page.
"""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, extract_function, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()

# ---------------------------------------------------------------- P1: one apiFetch for every request

API_STUBS = """
const calls = [];
let promptCount = 0, nextStatus = 200, nextBody = {};
async function fetch(path, cfg) { calls.push(path); const s = nextStatus, b = nextBody; return { ok: s < 400, status: s, text: async () => JSON.stringify(b) }; }
function showLoginCard(opts) { promptCount += 1; }
const document = { getElementById: () => null, activeElement: null };
"""
API_FUNCS = ["auth", "apiFetch", "onAuthLost", "onMustChange", "readApiPayload", "apiErrorText", "apiFailure", "validationDetailText", "callApi"]


def enclosing_function(text, pos):
    """Name of the last `function name(` (any indentation, so a mis-indented one cannot slip past the guard) that starts before pos."""
    names = [m for m in re.finditer(r"^[ \t]*(?:async )?function (\w+)\(", text, re.M) if m.start() < pos]
    return names[-1].group(1) if names else None


def test_every_raw_fetch_sits_in_one_of_the_allowed_functions():
    # callApi and the three uploads go through apiFetch; only the wrapper, the session check, the login, the logout and the download guard fetch directly
    allowed = {"apiFetch", "startPage", "submitLogin", "sessionAfterLogin", "signOut", "onNotAdmin"}   # round 3 G1: onNotAdmin re-reads /auth/session (apiFetch would recurse)
    found = {enclosing_function(SCRIPT, m.start()) for m in re.finditer(r"(?<![\w.])fetch\(", SCRIPT)}
    assert found <= allowed, found - allowed
    assert "apiFetch" in found


@needs_node
def test_parallel_401s_show_the_login_card_once():
    out = run_node(API_STUBS, API_FUNCS, """
      nextStatus = 401;
      const rs = await Promise.all([apiFetch("/a"), apiFetch("/b"), apiFetch("/c")]);
      const first = promptCount;
      auth.prompting = false;                      // the card was closed after a login: a later 401 shows it again
      await apiFetch("/d");
      console.log(JSON.stringify({ first, second: promptCount, statuses: rs.map(r => r.status) }));
    """)
    assert out == {"first": 1, "second": 2, "statuses": [401, 401, 401]}


@needs_node
def test_401_in_a_loader_is_an_error_without_a_status_line_and_503_is_a_normal_error():
    out = run_node(API_STUBS + "const out = { textContent: '' }; const announced = []; function announce(t, e) { announced.push(t); }\nfunction showFieldErrors() {}\n",
                   API_FUNCS + ["showError"], """
      nextStatus = 401; nextBody = { detail: "Treba sa prihlásiť." };
      let e401 = null; try { await callApi("/trips"); } catch (e) { e401 = e; showError(e); }
      const afterFirst = { prompts: promptCount, announced: announced.length, status: e401.status };
      auth.prompting = false;                       // the card was closed again: a 503 must not open it
      nextStatus = 503; nextBody = { detail: "Server je dočasne nedostupný, skús to znova." };
      let e503 = null; try { await callApi("/trips"); } catch (e) { e503 = e; showError(e); }
      console.log(JSON.stringify({ afterFirst, prompts: promptCount, announced, msg: e503.message, status: e503.status }));
    """)
    assert out["afterFirst"] == {"prompts": 1, "announced": 0, "status": 401}   # the login card is the message; no "Chyba 401" line
    assert out["prompts"] == 1 and out["status"] == 503                         # 503 never opens the login card
    assert out["announced"] == ["Chyba 503: Server je dočasne nedostupný, skús to znova."]


# ---------------------------------------------------------------- P2 + P3: page start and the login card

LOGIN_IDS = """login_view login_card login_title login_lead login_form login_name login_password login_toggle login_caps login_error login_submit login_wait login_wait_ring
login_wait_num login_wait_hint login_announce login_version change_form change_name change_current change_new change_repeat change_error change_submit change_caps
start_error_text start_error_retry""".split()

DOM = """
class El {
  constructor(id) { this.id = id; this.value = ""; this.textContent = ""; this.attrs = {}; this.cls = new Set(); this.style = {}; this.type = "text"; this.log = [];
    this.classList = { add: (...c) => c.forEach(x => this.cls.add(x)), remove: (...c) => c.forEach(x => this.cls.delete(x)), contains: c => this.cls.has(c),
      toggle: (c, on) => { if (on === undefined ? !this.cls.has(c) : on) this.cls.add(c); else this.cls.delete(c); } };
    this.hidden = false; this.disabled = false; this.offsetWidth = 1; this.inert = false; }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; } removeAttribute(k) { delete this.attrs[k]; }
  focus() { focusLog.push(this.id); } select() { focusLog.push("select:" + this.id); }
  addEventListener() {} querySelector() { return null; }
  contains(el) { return el === this || (this.kids || []).includes(el); }   // round 2 R4: showLoginCard asks whether the focus is inside the card
}
const focusLog = [];
const dom = {};
for (const id of %s) { dom[id] = new El(id); globalThis[id] = dom[id]; }
const document = { getElementById: id => dom[id] || null, activeElement: null, querySelectorAll: () => [], querySelector: () => null, body: new El("body"), documentElement: new El("html") };
const sessionStorage = {};
let metaCache = { version: "0.8.0" };
async function callApi() { return metaCache; }
function setAppInert() {}
""" % json.dumps(LOGIN_IDS)


@needs_node
def test_start_page_decides_by_the_session_answer():
    stubs = DOM + """
const seen = []; let reply = null, boom = false;
async function fetch(path, cfg) { seen.push(path + " " + JSON.stringify(cfg || null)); if (boom) throw new Error("net"); return { ok: reply.status < 400, status: reply.status, text: async () => JSON.stringify(reply.body || {}) }; }
function initTheme() { seen.push("theme"); }
async function enterApp(s) { seen.push("app:" + s.name); }
function showLoginCard(o) { seen.push("login:" + JSON.stringify(o)); }
function showStartError(t) { seen.push("error:" + t); }
"""
    out = run_node(stubs, ["auth", "readApiPayload", "startPage"], """
      const runs = {};
      for (const [label, r, b] of [["ok", { status: 200, body: { name: "anna" } }, false], ["401", { status: 401 }, false], ["503", { status: 503 }, false], ["500", { status: 500 }, false], ["net", { status: 200 }, true]]) {
        seen.length = 0; reply = r; boom = b;
        await startPage();
        runs[label] = seen.slice();
      }
      console.log(JSON.stringify(runs));
    """)
    assert out["ok"][0] == "theme" and out["ok"][2] == "app:anna"          # the theme is set first, so the login card is dark when the user chose dark
    assert out["ok"][1].startswith("/auth/session")                      # the session check is a plain request (a 401 is an answer here, not an expiry)
    assert out["401"][-1] == 'login:{"expired":false}'                   # first start: no "expired" text
    for label in ("503", "500", "net"):
        assert out[label][-1].startswith("error:") and not any(x.startswith("login") or x.startswith("app") for x in out[label]), label


def test_the_page_starts_with_startPage_and_bootstrap_stays_for_the_tests():
    assert SCRIPT.rstrip().endswith("startPage();")
    assert extract_function(SCRIPT, "bootstrap") and "startPage" not in extract_function(SCRIPT, "bootstrap")
    assert not re.search(r"^\s*bootstrap\(\);", SCRIPT, re.M)


LOGIN_FUNCS = ["auth", "LOGIN_LIMITS", "readApiPayload", "loginProblem", "sessionAfterLogin", "setLoginBusy", "startLoginWait", "stopLoginWait", "tickLoginWait", "submitLogin"]
LOGIN_STUBS = DOM + """
let reply = null, hang = false, enterCalls = [], fetchCalls = [], sessionCalls = [];
let sessionStatus = 200, sessionBody = null;
async function fetch(path, cfg) {
  if (path === "/auth/session") { sessionCalls.push(1); return { ok: sessionStatus < 400, status: sessionStatus, text: async () => JSON.stringify(sessionBody || reply.body || {}) }; }
  fetchCalls.push({ path, body: JSON.parse(cfg.body), method: cfg.method });
  if (hang) return new Promise((_, rej) => cfg.signal.addEventListener("abort", () => rej(new Error("aborted"))));
  return { ok: reply.status < 400, status: reply.status, text: async () => JSON.stringify(reply.body || {}), headers: { get: () => null } };
}
async function enterApp(s) { enterCalls.push(s.name); }
function setTimeout(fn, ms) { return { fn, ms }; } function clearTimeout() {} function setInterval(fn, ms) { return { fn, ms }; } function clearInterval() {}
"""


@needs_node
def test_login_success_enters_the_app_and_never_keeps_the_password():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = " anna "; login_password.value = "tajne-heslo-123456";
      reply = { status: 200, body: { name: "anna", role: "user", must_change_password: false } };
      const during = [];
      await submitLogin({ preventDefault() {} });
      console.log(JSON.stringify({ calls: fetchCalls, enter: enterCalls, pw: login_password.value, busy: login_submit.getAttribute("aria-busy") }));
    """)
    assert out["calls"] == [{"path": "/auth/login", "body": {"name": "anna", "password": "tajne-heslo-123456"}, "method": "POST"}]
    assert out["enter"] == ["anna"] and out["pw"] == "" and out["busy"] in (None, "false")


@needs_node
def test_empty_fields_do_not_call_the_server():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "";
      await submitLogin({ preventDefault() {} });
      console.log(JSON.stringify({ calls: fetchCalls.length, err: login_error.textContent, focus: focusLog.slice() }));
    """)
    assert out["calls"] == 0 and out["err"] == "Zadaj meno a heslo." and out["focus"] == ["login_password"]


@needs_node
def test_wrong_password_shakes_keeps_the_name_and_selects_the_password_field():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "zle";
      reply = { status: 401, body: { detail: "Meno alebo heslo nie je správne." } };
      await submitLogin({ preventDefault() {} });
      console.log(JSON.stringify({ err: login_error.textContent, name: login_name.value, shake: login_card.cls.has("shake"), focus: focusLog.slice(),
        invalid: login_password.getAttribute("aria-invalid"), enter: enterCalls }));
    """)
    assert out["err"] == "Meno alebo heslo nie je správne." and out["name"] == "anna" and out["shake"] is True
    assert out["focus"] == ["login_password", "select:login_password"] and out["invalid"] == "true" and out["enter"] == []


@needs_node
def test_other_failures_are_plain_messages_without_shake():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      const got = [];
      for (const [status, detail] of [[503, "Server je dočasne nedostupný, skús to znova."], [403, "Požiadavka z inej stránky sa nepovolila."], [400, "Zadaj meno a heslo."]]) {
        login_name.value = "anna"; login_password.value = "x"; reply = { status, body: { detail } };
        await submitLogin({ preventDefault() {} });
        got.push([login_error.textContent, login_card.cls.has("shake")]);
      }
      console.log(JSON.stringify(got));
    """)
    assert out == [["Server je dočasne nedostupný, skús to znova.", False], ["Požiadavka z inej stránky sa nepovolila.", False], ["Zadaj meno a heslo.", False]]


@needs_node
def test_busy_state_blocks_a_second_submit_and_the_15_second_timeout_ends_it():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "x"; hang = true;
      let timer = null;
      const timers = [];
      const p1 = submitLogin({ preventDefault() {} }, (fn, ms) => { timers.push(ms); timer = fn; return 1; }, () => {});
      const busyNow = { aria: login_submit.getAttribute("aria-busy"), text: login_submit.textContent };
      await submitLogin({ preventDefault() {} });            // second Enter while waiting: ignored
      const callsWhileBusy = fetchCalls.length;
      timer();                                               // 15 s pass
      await p1;
      console.log(JSON.stringify({ busyNow, callsWhileBusy, timers, err: login_error.textContent, after: login_submit.getAttribute("aria-busy"), text: login_submit.textContent, name: login_name.value }));
    """)
    assert out["busyNow"] == {"aria": "true", "text": "Overujem…"} and out["callsWhileBusy"] == 1 and out["timers"] == [15000]
    assert out["err"] == "Server neodpovedá. Skús to znova." and out["after"] in (None, "false") and out["text"] == "Prihlásiť sa" and out["name"] == "anna"


@needs_node
def test_wait_ring_counts_down_from_retry_after_and_unlocks():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "x";
      reply = { status: 429, body: { detail: "Prihlásenie je dočasne zamknuté, skús o 60 s.", retry_after: 60 } };
      await submitLogin({ preventDefault() {} });
      const start = { num: login_wait_num.textContent, hint: login_wait_hint.textContent, shown: login_wait.cls.has("show"), aria: login_submit.getAttribute("aria-disabled"),
        announce: login_announce.textContent, ring: login_wait_ring.style.strokeDashoffset };
      const until = auth.wait.until;
      tickLoginWait(until - 30000);
      const half = { num: login_wait_num.textContent, hint: login_wait_hint.textContent, ring: login_wait_ring.style.strokeDashoffset, announce: login_announce.textContent };
      tickLoginWait(until + 10);
      console.log(JSON.stringify({ start, half, end: { shown: login_wait.cls.has("show"), aria: login_submit.getAttribute("aria-disabled"), wait: auth.wait } }));
    """)
    assert out["start"]["num"] == "60" and out["start"]["hint"] == "Prihlásenie je dočasne zamknuté, skús o 60 s." and out["start"]["shown"] and out["start"]["aria"] is None   # round 2 V1b: the countdown is information only, the submit is not aria-disabled
    assert out["start"]["announce"] == "Prihlásenie je dočasne zamknuté, skús o 60 s."
    assert out["half"]["num"] == "30" and out["half"]["hint"] == "Prihlásenie je dočasne zamknuté, skús o 30 s." and out["half"]["announce"] == out["start"]["announce"]   # announced once
    assert out["half"]["ring"] != out["start"]["ring"]
    assert out["end"] == {"shown": False, "aria": None, "wait": None}


@needs_node
def test_a_submit_during_the_wait_is_sent():   # round 2 V1b: used to be "ignored" (calls == 1); a lock must never hold back the correct password
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "x";
      reply = { status: 429, body: { retry_after: 20 } };
      await submitLogin({ preventDefault() {} });
      await submitLogin({ preventDefault() {} });
      console.log(JSON.stringify({ calls: fetchCalls.length }));
    """)
    assert out["calls"] == 2


def test_login_markup_has_labels_autocomplete_and_the_accessible_controls():
    login = HTML[HTML.index('id="login_view"'):HTML.index("<script>")]
    assert re.search(r'<label for="login_name">Meno</label>', login) and re.search(r'<label for="login_password">Heslo</label>', login)
    assert re.search(r'<input[^>]*id="login_name"[^>]*autocomplete="username"', login) and 'autocapitalize="none"' in login
    assert re.search(r'<input[^>]*id="login_password"[^>]*type="password"[^>]*autocomplete="current-password"', login)
    assert re.search(r'<button[^>]*id="login_toggle"[^>]*type="button"[^>]*aria-pressed="false"', login)
    assert re.search(r'id="login_submit"[^>]*type="submit"', login) and ">Prihlásiť sa<" in login
    assert 'id="login_wait"' in login and 'role="timer"' in login and 'id="login_caps"' in login and 'id="login_version"' in login
    assert re.search(r'<form[^>]*id="login_form"', login) and "Prihlásenie</h2>" in login.replace("\n", "")
    # forced change of the password: the new-password fields are marked for the password manager
    assert re.search(r'<input[^>]*id="change_current"[^>]*autocomplete="current-password"', login)
    assert len(re.findall(r'autocomplete="new-password"', login)) == 2 and re.search(r'<input[^>]*id="change_name"[^>]*autocomplete="username"', login)
    assert "<svg" in login and "<img" not in login and "http" not in re.sub(r'xmlns="http://www.w3.org/2000/svg"', "", login)   # inline mark only, nothing from outside


def test_login_card_sits_outside_the_app_and_the_shake_respects_reduced_motion():
    assert HTML.index('id="login_view"') > HTML.index('id="main"')
    style = HTML[HTML.index("<style>"):HTML.index("</style>")]
    assert re.search(r"@media \(prefers-reduced-motion: reduce\)\s*\{[^}]*\.login-card\.shake[^}]*animation: none", style, re.S)
    frames = re.search(r"@keyframes login-shake\s*\{(.*?)\n\s*\}\s*\n", style, re.S).group(1)
    assert max(int(v) for v in re.findall(r"translateX\((-?\d+)px\)", frames) + [0]) <= 8 and min(int(v) for v in re.findall(r"translateX\((-?\d+)px\)", frames)) >= -8
    assert re.search(r"\.login-card\.shake\s*\{[^}]*animation:[^;]*450ms", style)


FORCED_FUNCS = ["auth", "readApiPayload", "apiFetch", "changeOwnPassword", "lockAfterWait", "submitForcedChange"]
FORCED_STUBS = DOM + """
let reply = null, sent = [], enterCalls = [];
async function fetch(path, cfg) { sent.push({ path, body: JSON.parse(cfg.body) }); return { ok: reply.status < 400, status: reply.status, text: async () => JSON.stringify(reply.body || {}) }; }
async function enterApp(s) { enterCalls.push(s); }
const announced = []; function announce(t) { announced.push(t); }   // round 2 V11: the forced change says "Heslo bolo zmenené." after entering
"""


@needs_node
def test_forced_change_checks_the_new_password_before_asking_the_server_then_enters_the_app():
    out = run_node(FORCED_STUBS, FORCED_FUNCS, """
      auth.session = { name: "anna", role: "user", must_change_password: true };
      const errs = [];
      for (const [cur, nw, rep] of [["", "x".repeat(15), "x".repeat(15)], ["old", "short", "short"], ["old", "x".repeat(15), "y".repeat(15)]]) {
        change_current.value = cur; change_new.value = nw; change_repeat.value = rep;
        await submitForcedChange({ preventDefault() {} });
        errs.push(change_error.textContent);
      }
      const untouched = sent.length;
      reply = { status: 400, body: { detail: "Súčasné heslo nie je správne." } };
      change_current.value = "old"; change_new.value = "n".repeat(16); change_repeat.value = "n".repeat(16);
      await submitForcedChange({ preventDefault() {} });
      const wrong = change_error.textContent;
      reply = { status: 204 };
      await submitForcedChange({ preventDefault() {} });
      console.log(JSON.stringify({ errs, untouched, wrong, enter: enterCalls, body: sent[sent.length - 1], busyText: change_submit.textContent }));
    """)
    assert out["errs"] == ["Zadaj súčasné heslo.", "Nové heslo musí mať aspoň 15 znakov.", "Nové heslá sa nezhodujú."] and out["untouched"] == 0
    assert out["wrong"] == "Súčasné heslo nie je správne."
    assert out["enter"] == [{"name": "anna", "role": "user", "must_change_password": False}]
    assert out["body"] == {"path": "/auth/password", "body": {"current_password": "old", "new_password": "n" * 16}} and out["busyText"] == "Zmeniť heslo"


# ---------------------------------------------------------------- P4: user chip, menu, logout

CHIP_STUBS = DOM + """
const chipIds = ["user_menu", "user_chip", "user_chip_avatar", "user_chip_name", "user_chip_role", "account_title"];
for (const id of chipIds) { dom[id] = new El(id); globalThis[id] = dom[id]; }
user_menu.open = true; user_menu.contains = el => el === user_chip;
user_menu.querySelector = () => user_chip;
const tabsOpened = []; function openTab(t) { tabsOpened.push(t); }
const reloads = []; const location = { reload() { reloads.push(1); } };
const posted = []; let logoutFails = false;
async function fetch(path, cfg) { posted.push(path + " " + cfg.method); if (logoutFails) throw new Error("net"); return { status: 204, ok: true, text: async () => "" }; }
"""


@needs_node
def test_chip_shows_name_and_role_and_sets_the_role_of_the_page():
    out = run_node(CHIP_STUBS, ["auth", "roleLabel", "applySession"], """
      const rows = [];
      for (const s of [{ name: "anna", display_name: "Anna Nováková", role: "user", emergency: false }, { name: "root", display_name: "root", role: "admin", emergency: true },
                       { name: "boss", display_name: "", role: "admin", emergency: false }, { name: "x", display_name: "<img src=x onerror=alert(1)>", role: "user", emergency: false }]) {
        applySession(s);
        rows.push([document.body.getAttribute("data-role"), user_chip_name.textContent, user_chip_role.textContent, user_chip_avatar.textContent]);
      }
      console.log(JSON.stringify(rows));
    """)
    assert out == [["user", "Anna Nováková", "používateľ", "A"], ["admin", "root", "núdzový účet", "R"], ["admin", "boss", "správca", "B"],
                   ["user", "<img src=x onerror=alert(1)>", "používateľ", "<"]]


@needs_node
def test_escape_closes_the_user_menu_and_returns_focus_and_a_click_outside_closes_it():
    out = run_node(CHIP_STUBS, ["closeUserMenu", "userMenuKeydown", "userMenuOutside"], """
      userMenuKeydown({ key: "Enter" });
      const stays = user_menu.open;
      user_menu.removeAttribute = () => { user_menu.open = false; };
      userMenuKeydown({ key: "Escape" });
      const closed = !user_menu.open, focus = focusLog.slice();
      user_menu.open = true; userMenuOutside({ target: user_chip });
      const insideStays = user_menu.open;
      userMenuOutside({ target: {} });
      console.log(JSON.stringify({ stays, closed, focus, insideStays, outside: user_menu.open }));
    """)
    assert out == {"stays": True, "closed": True, "focus": ["user_chip"], "insideStays": True, "outside": False}


# round 1 (item 3): the page reloads only after a confirmed 204; the old test pinned "reload even when the request fails", which hid a failed sign-out
@needs_node
def test_sign_out_reloads_only_after_a_confirmed_success():
    out = run_node(CHIP_STUBS + """
const shown = []; function showError(m) { shown.push(m); }
let logoutStatus = 204;
async function fetch(path, cfg) { posted.push(path + " " + cfg.method); if (logoutFails) throw new Error("net"); return { status: logoutStatus, ok: logoutStatus < 400, text: async () => "" }; }
""", ["auth", "signOut"], """
      const rows = {};
      await signOut(); rows.ok = { reloads: reloads.length, shown: shown.splice(0) };
      for (const st of [500, 403]) { logoutStatus = st; const before = reloads.length; await signOut(); rows[st] = { reloaded: reloads.length - before, shown: shown.splice(0) }; }
      logoutStatus = 204; logoutFails = true; const before = reloads.length; await signOut(); rows.reject = { reloaded: reloads.length - before, shown: shown.splice(0) };
      console.log(JSON.stringify({ rows, posted: posted.length }));
    """)
    msg = ["Odhlásenie sa nepodarilo, skús to znova."]
    assert out["rows"]["ok"] == {"reloads": 1, "shown": []}
    for k in ("500", "403", "reject"):
        assert out["rows"][k] == {"reloaded": 0, "shown": msg}, (k, out)
    assert out["posted"] == 4


@needs_node
def test_my_account_opens_the_settings_tab_and_the_account_card():
    out = run_node(CHIP_STUBS, ["closeUserMenu", "openMyAccount"], """
      user_menu.removeAttribute = () => { user_menu.open = false; };
      openMyAccount();
      console.log(JSON.stringify({ tabs: tabsOpened, menu: user_menu.open, focus: focusLog.slice() }));
    """)
    assert out["tabs"] == ["nastavenia"] and out["menu"] is False and out["focus"][-1] == "account_title"


def test_chip_markup_reuses_the_menu_pattern_and_logout_is_red():
    chip = re.search(r'<details class="menu user-menu" id="user_menu">.*?</details>', HTML, re.S).group(0)
    assert re.search(r'<summary id="user_chip"', chip) and "Môj účet</button>" in chip and re.search(r'class="menu-logout"[^>]*onclick="signOut\(\)"[^>]*>Odhlásiť</button>', chip)
    assert HTML.index('id="theme_toggle"') < HTML.index('id="user_menu"') < HTML.index("</header>")
    assert re.search(r"\.menu-items button\.menu-logout\s*\{[^}]*color: var\(--danger\)", HTML)


# ---------------------------------------------------------------- P5: Môj účet, Používatelia, admin-only controls

@needs_node
def test_generated_password_is_16_characters_from_a_readable_alphabet_without_modulo_bias():
    out = run_node("", ["USER_PW", "randomBytes", "generatePassword"], """
      const a = generatePassword(), b = generatePassword();
      const len = USER_PW.alphabet.length;
      // a source that returns only bytes above the last full run of the alphabet would loop forever with a naive modulo: those bytes must be skipped
      const feed = [255, 254, 250, 0, 1, 2];                        // 255, 254, 250 are >= 228 for 57 letters (rejected), the rest are used
      const fixed = generatePassword(3, n => Uint8Array.from(feed.concat(feed, feed, feed)));
      console.log(JSON.stringify({ a, b, len, fixed, alphabet: USER_PW.alphabet }));
    """)
    assert len(out["a"]) == 16 and out["a"] != out["b"] and set(out["a"]) <= set(out["alphabet"])
    assert not set("0O1lI") & set(out["alphabet"]) and out["len"] == 57
    assert out["fixed"] == out["alphabet"][0] + out["alphabet"][1] + out["alphabet"][2]
    assert "crypto.getRandomValues" in extract_function(SCRIPT, "randomBytes") and "Math.random" not in SCRIPT[SCRIPT.index("const USER_PW"):SCRIPT.index("function usersTableHtml")]


USERS = {"emergency": {"name": "root"}, "users": [
    {"id": 1, "name": "anna", "display_name": "<img src=x onerror=alert(1)>", "role": "user", "is_active": True, "must_change_password": True, "last_login_at": None, "created_at": "2026-12-01T10:00:00", "locked_for_seconds": 0},
    {"id": 2, "name": "boss", "display_name": "Šéf", "role": "admin", "is_active": True, "must_change_password": False, "last_login_at": "2026-12-14T08:30:00", "created_at": "2026-12-01T10:00:00", "locked_for_seconds": 0},
    {"id": 3, "name": "off", "display_name": "", "role": "user", "is_active": False, "must_change_password": False, "last_login_at": None, "created_at": "2026-12-01T10:00:00", "locked_for_seconds": 42}]}
TABLE_FUNCS = ["esc", "escapeAttr", "roleLabel", "formatLoginTime", "userRowActions", "usersTableHtml"]


@needs_node
def test_users_table_escapes_values_marks_the_emergency_row_read_only_and_guards_the_own_row():
    out = run_node("", TABLE_FUNCS, f"""
      const html = usersTableHtml({json.dumps(USERS)}, {{ name: "boss", role: "admin", emergency: false }});
      console.log(JSON.stringify({{ html }}));
    """)
    html = out["html"]
    assert "<img" not in html and "&lt;img src=x onerror=alert(1)&gt;" in html            # free text of a name never becomes markup
    assert html.count("núdzový účet") >= 1 and "Portainer" in html and "záložný kľúč" in html
    emergency_row = html[html.index("root"):html.index("anna")]
    assert "<button" not in emergency_row                                                  # read-only
    own_row = re.search(r"<tr>(?:(?!</tr>).)*>boss<(?:(?!</tr>).)*</tr>", html, re.S).group(0)
    assert own_row.count("disabled") == 4 and "Svoje heslo meň v časti Môj účet." in own_row   # no new password (Môj účet), not off, not demote, not delete
    assert "Odomknúť" in html[html.index("off"):] and "Zapnúť" in html[html.index("off"):] and "Odomknúť" not in html[:html.index("off")]
    assert "musí zmeniť heslo" in html and 'userAction("reset", 1)' in html and 'userAction("reset", 2)' not in html


@needs_node
def test_user_actions_call_the_documented_routes_and_delete_asks_first():
    stubs = """
const calls = []; let answer = false, announced = [], loaded = 0, dialogs = [];
let usersCache = [{ id: 7, name: "anna", role: "user", is_active: true }, { id: 8, name: "boss", role: "admin", is_active: false }];
async function callApi(path, method, body) { calls.push([method || "GET", path, body || null]); return ""; }
async function askConfirm(title, text, ok) { calls.push(["ask", title, ok]); return answer; }
async function loadUsers() { loaded += 1; }
function announce(t, e) { announced.push([t, Boolean(e)]); }
function openUserDialog(mode, user) { dialogs.push([mode, user.id]); }
function showError(e) { announced.push([String(e), true]); }
"""
    out = run_node(stubs, ["userAction"], """
      await userAction("delete", 7);                     // refused: nothing is sent
      const afterNo = calls.slice();
      answer = true;
      await userAction("delete", 7); await userAction("toggle", 7); await userAction("toggle", 8); await userAction("role", 7); await userAction("role", 8);
      await userAction("unlock", 7); await userAction("reset", 7); await userAction("toggle", 99);
      console.log(JSON.stringify({ afterNo, calls, dialogs, loaded, announced }));
    """)
    assert out["afterNo"] == [["ask", "Zmazať používateľa anna?", "Zmazať"]]
    assert out["calls"][2:] == [["DELETE", "/users/7", None], ["PUT", "/users/7", {"is_active": False}], ["PUT", "/users/8", {"is_active": True}],
                                ["PUT", "/users/7", {"role": "admin"}], ["PUT", "/users/8", {"role": "user"}], ["POST", "/users/7/unlock", None]]
    assert out["dialogs"] == [["reset", 7]] and out["loaded"] == 6
    assert out["announced"][-1] == ["Používateľ sa už nenašiel, načítaj zoznam znova.", True]


DIALOG_STUBS = DOM + """
for (const id of ["u_name", "u_display", "u_role", "u_password", "u_submit", "user_result", "user_result_name", "user_result_pw", "user_form", "user_fields_new", "user_for", "user_for_name", "modal_user_title", "u_note", "user_result_done"]) { dom[id] = new El(id); globalThis[id] = dom[id]; }
const calls = []; let usersLoaded = 0, reply = {}; let activeModalId = "modal_user";
async function callApi(path, method, body) { calls.push([method, path, body]); if (reply.fail) throw new Error("Chyba 409: Meno už existuje."); return {}; }
async function loadUsers() { usersLoaded += 1; }
function announce(t, e) { dom.shown = [t, e]; } function showError(e) { dom.shown = [String(e.message || e), true]; }
const userDialog = { mode: "create", id: null, busy: false, name: "" };
"""


@needs_node
def test_add_user_dialog_checks_the_input_then_creates_and_shows_the_password_once():
    out = run_node(DIALOG_STUBS, ["esc", "escapeAttr", "submitUserDialog", "showUserResult"], """
      const msgs = [];
      u_name.value = "ab"; u_display.value = ""; u_role.value = "user"; u_password.value = "x".repeat(16);
      await submitUserDialog({ preventDefault() {} }); msgs.push(dom.shown[0]);
      u_name.value = "anna.n"; u_password.value = "short";
      await submitUserDialog({ preventDefault() {} }); msgs.push(dom.shown[0]);
      const none = calls.length;
      u_password.value = "Abcdefghjkmnpqrs";
      await submitUserDialog({ preventDefault() {} });
      console.log(JSON.stringify({ msgs, none, calls, loaded: usersLoaded, result: user_result.cls.has("is-hidden"), pw: user_result_pw.textContent, form: user_form.cls.has("is-hidden"), focus: focusLog.slice() }));
    """)
    assert out["msgs"][0] == "Meno môže obsahovať len písmená bez diakritiky, číslice, bodku, podčiarkovník a pomlčku (3 až 32 znakov)." and out["msgs"][1] == "Heslo musí mať aspoň 15 znakov." and out["none"] == 0
    assert out["calls"] == [["POST", "/users", {"name": "anna.n", "display_name": None, "role": "user", "password": "Abcdefghjkmnpqrs"}]]
    assert out["loaded"] == 1 and out["result"] is False and out["pw"] == "Abcdefghjkmnpqrs" and out["form"] is True
    assert out["focus"][-1] == "user_result_done"   # the focus stays in the dialog (Escape then wipes the password)


@needs_node
def test_reset_password_dialog_puts_the_new_password_and_a_failure_keeps_the_form():
    out = run_node(DIALOG_STUBS, ["esc", "escapeAttr", "submitUserDialog", "showUserResult"], """
      userDialog.mode = "reset"; userDialog.id = 9; userDialog.name = "anna";
      u_password.value = "Abcdefghjkmnpqrs";
      await submitUserDialog({ preventDefault() {} });
      const ok = { calls: calls.slice(), result: user_result.cls.has("is-hidden") };
      calls.length = 0; user_result.classList.add("is-hidden"); reply.fail = true;
      userDialog.mode = "create"; u_name.value = "anna"; u_password.value = "Abcdefghjkmnpqrs";
      await submitUserDialog({ preventDefault() {} });
      console.log(JSON.stringify({ ok, failShown: dom.shown, resultHidden: user_result.cls.has("is-hidden"), busy: userDialog.busy }));
    """)
    assert out["ok"] == {"calls": [["PUT", "/users/9/password", {"password": "Abcdefghjkmnpqrs"}]], "result": False}
    assert out["failShown"] == ["Chyba 409: Meno už existuje.", True] and out["resultHidden"] is True and out["busy"] is False


@needs_node
def test_own_account_form_changes_the_password_and_the_emergency_account_has_no_form():
    stubs = DOM + """
for (const id of ["account_info", "account_name", "account_form", "account_emergency_note", "account_current", "account_new", "account_repeat", "account_error", "account_submit"]) { dom[id] = new El(id); globalThis[id] = dom[id]; }
let problem = null; const said = [];
async function changeOwnPassword() { return problem; }
function announce(t) { said.push(t); }
function roleLabel(s) { return s.emergency ? "núdzový účet" : "správca"; }
"""
    out = run_node(stubs, ["auth", "renderAccount", "lockAfterWait", "submitAccountPassword"], """
      renderAccount({ name: "root", display_name: "root", role: "admin", emergency: true });
      const emergency = { form: account_form.cls.has("is-hidden"), note: account_emergency_note.cls.has("is-hidden") };
      renderAccount({ name: "anna", display_name: "Anna", role: "admin", emergency: false });
      const normal = { form: account_form.cls.has("is-hidden"), note: account_emergency_note.cls.has("is-hidden"), info: account_info.textContent, name: account_name.value };
      account_current.value = "a"; account_new.value = "b"; account_repeat.value = "b";
      problem = "Súčasné heslo nie je správne.";
      await submitAccountPassword({ preventDefault() {} });
      const bad = { err: account_error.textContent, kept: account_new.value };
      problem = null;
      await submitAccountPassword({ preventDefault() {} });
      console.log(JSON.stringify({ emergency, normal, bad, done: { err: account_error.textContent, fields: [account_current.value, account_new.value, account_repeat.value], said } }));
    """)
    assert out["emergency"] == {"form": True, "note": False}
    assert out["normal"] == {"form": False, "note": True, "info": "Prihlásený ako Anna (správca).", "name": "anna"}
    assert out["bad"] == {"err": "Súčasné heslo nie je správne.", "kept": "b"}
    assert out["done"] == {"err": "", "fields": ["", "", ""], "said": ["Heslo bolo zmenené. Ostatné prihlásenia sa ukončili."]}


@needs_node
def test_confirm_dialog_resolves_with_the_answer_and_escape_means_no():
    stubs = DOM + """
for (const id of ["modal_confirm", "confirm_title", "confirm_text", "confirm_ok", "confirm_cancel"]) { dom[id] = new El(id); globalThis[id] = dom[id]; }
const opened = [], closed = []; let confirmResolve = null;
function openModalById(id, focus) { opened.push([id, focus]); } function closeModalById(id) { closed.push(id); }
"""
    out = run_node(stubs, ["askConfirm", "answerConfirm"], """
      const p1 = askConfirm("Zmazať?", "Text.", "Zmazať");
      const shown = [confirm_title.textContent, confirm_text.textContent, confirm_ok.textContent, opened.slice()];
      answerConfirm(false); const no = await p1;
      const p2 = askConfirm("Zmazať?", "Text.", "Zmazať"); answerConfirm(true); const yes = await p2;
      answerConfirm(true);                                // a stray second answer does nothing
      console.log(JSON.stringify({ shown, no, yes, closed }));
    """)
    assert out["shown"] == ["Zmazať?", "Text.", "Zmazať", [["modal_confirm", "confirm_cancel"]]]   # the focus starts on the safe button
    assert out["no"] is False and out["yes"] is True and out["closed"] == ["modal_confirm"] * 2


def test_account_and_users_cards_live_in_the_one_settings_grid_with_unique_ids_and_password_manager_attributes():
    nastavenia = HTML[HTML.index('<section id="tab-nastavenia"'):HTML.index('<div class="modal" id="modal_trip"')]
    assert nastavenia.count('<div class="grid">') == 1
    account = re.search(r'<div class="card card-account" id="account_card">.*?</form>', nastavenia, re.S).group(0)
    assert 'id="account_title" tabindex="-1">Môj účet</h2>' in account and 'autocomplete="current-password"' in account and account.count('autocomplete="new-password"') == 2
    assert re.search(r'<input[^>]*id="account_name"[^>]*autocomplete="username"', account)
    users = re.search(r'<div class="card card-wide admin-only" id="users_card">.*?</table>', nastavenia, re.S).group(0)
    assert "Používatelia" in users and 'id="users_table"' in users and "openUserDialog('create')" in users
    ids = re.findall(r'\bid="([^"]+)"', HTML.split("<script>")[0])
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})
    dialog = re.search(r'<div class="modal" id="modal_user" role="dialog" aria-modal="true".*?</form>', HTML, re.S).group(0)
    assert re.search(r'<input[^>]*id="u_password"[^>]*autocomplete="off"[^>]*data-lpignore="true"', dialog)
    # round 1 item 12: the generated password is not offered for saving (was new-password)
    assert "len teraz" in dialog
    assert re.search(r'<input[^>]*id="u_name"[^>]*autocomplete="off"', dialog)
    assert 'id="modal_confirm" role="alertdialog" aria-modal="true"' in HTML   # a destructive question is an alertdialog; the native confirm() count of test_ui_guards stays 14


ADMIN_ONLY_ELEMENTS = [
    r'<div class="card admin-only">\s*<h2>Nové auto</h2>', r'<div class="card admin-only">\s*<h2>Nový vodič</h2>',
    r'<button class="admin-only" onclick="bulkDeleteVehicles\(\)">', r'<button class="admin-only" onclick="bulkDeleteDrivers\(\)">',
    r'<div class="row admin-only">\s*<div><label>Dátum</label><input id="holiday_date"', r'<button class="admin-only" onclick="createHoliday\(\)">',
    r'<div class="admin-only" id="settings_controls">',
]


def test_admin_only_controls_carry_the_class_and_the_stylesheet_hides_them_unless_the_role_is_admin():
    for pattern in ADMIN_ONLY_ELEMENTS:
        assert re.search(pattern, HTML), pattern
    style = HTML[HTML.index("<style>"):HTML.index("</style>")]
    assert re.search(r'body:not\(\[data-role="admin"\]\) \.admin-only[^{]*\{\s*display: none !important;', style)
    # elements written by the table builders and the backup card (their markup is pinned by older tests) are hidden by selector
    # round 1: the two :has() targets (backup card, selection columns) now carry the class admin-only themselves (tests/test_ui_round1_080.py)
    for selector in ('#sel_count_vehicles', '#sel_count_drivers', '#vehicles_table .actions-col', '#drivers_table .actions-col', '#holidays_table .actions-col'):
        assert selector in style, selector
    hide_rule = re.search(r'body:not\(\[data-role="admin"\]\) \.admin-only,(.*?)\{\s*display: none !important;', style, re.S).group(1)
    for selector in ('#vehicles_table .actions-col', '#holidays_table .actions-col'):
        assert selector in hide_rule
    # the settings write controls (save, logo upload) sit inside the wrapper that is hidden
    wrapper = re.search(r'<div class="admin-only" id="settings_controls">(.*?)</div>\s*</div>\s*<div class="card">\s*<h2>Import zákazníkov', HTML, re.S).group(1)
    for needed in ('onclick="saveSettings()"', 'onclick="uploadLogo()"', 'id="s_logo_file"', 'id="s_company_name"'):
        assert needed in wrapper, needed
    # customers, plans and trips stay available to every role: nothing there is admin-only
    for name in ("openAddTrip", "createCustomer", "importCustomersCsv", "createMonthPlan", "bulkDeleteCustomers"):
        assert not re.search(rf'admin-only[^>]*{name}|{name}[^>]*admin-only', HTML), name


# ---------------------------------------------------------------- P6: every download goes through one door (round 1: apiFetch + blob)

DOWNLOAD_FUNCTIONS = ["downloadBackupJson", "downloadTripsCsv", "downloadTripsXlsx", "downloadMonthPlanFullXlsx", "downloadFilteredTripsCsv", "downloadFilteredTripsXlsx", "downloadReportCsv"]
def test_the_seven_downloads_use_openDownload_and_nothing_else_opens_a_window():
    for name in DOWNLOAD_FUNCTIONS:
        code = extract_function(SCRIPT, name)
        assert code and "openDownload(" in code and "window.open(" not in code, name
    # round 1: the file is fetched through apiFetch and saved through a link; no window is opened at all (behaviour tests: test_ui_round1_080.py)
    assert "window.open(" not in SCRIPT


# ---------------------------------------------------------------- P7: the Sviatky list scrolls inside a fixed height

def test_holiday_table_wrapper_has_a_fixed_height_with_its_own_scrollbar_and_a_sticky_header():
    style = HTML[HTML.index("<style>"):HTML.index("</style>")]
    rule = re.search(r"\.card-holidays \.table-wrap\s*\{([^}]*)\}", style).group(1)
    height = int(re.search(r"max-height:\s*(\d+)px", rule).group(1))
    assert 300 <= height <= 380 and re.search(r"overflow-y:\s*auto", rule)
    assert re.search(r"\.card-holidays th\s*\{[^}]*position:\s*sticky;[^}]*top:\s*0", style)
    # only that wrapper is limited: the other tables keep growing with their rows, and the card itself has no fixed height
    assert len(re.findall(r"max-height:\s*\d+px", style)) == len(re.findall(r"max-height:\s*\d+px", re.sub(r"\.card-holidays \.table-wrap\s*\{[^}]*\}", "", style))) + 1
    assert not re.search(r"\.card-holidays\s*\{[^}]*(?<!-)height", style)
    assert '<div class="table-wrap"><table id="holidays_table"></table></div>' in HTML


# ---------------------------------------------------------------- P9: gap sweep (entering the app, inert page, escaping, Escape in the card)

ENTER_STUBS = """
const log = []; let booted = 0;
const document = { body: { setAttribute() {} }, querySelectorAll: () => [] };
const location = { reload() { log.push("reload"); } };
function applySession(s) { log.push("apply:" + s.name); } function renderAccount(s) { log.push("account:" + s.name); }
function showLoginCard(o) { log.push("card:" + JSON.stringify(o)); } function hideLoginCard() { log.push("hide"); }
async function bootstrap() { booted += 1; log.push("bootstrap"); }
async function loadUsers() { log.push("users"); } function showError(e) { log.push("error:" + e); }
"""


@needs_node
def test_entering_the_app_loads_the_page_once_asks_a_forced_change_first_and_reloads_for_another_person():
    out = run_node(ENTER_STUBS, ["auth", "enterApp"], """
      const runs = {};
      await enterApp({ name: "anna", role: "user", must_change_password: true });
      runs.forced = log.splice(0);                                   // nothing loads before the password is changed (the server answers 403)
      await enterApp({ name: "anna", role: "user", must_change_password: false });
      runs.user = log.splice(0);
      await enterApp({ name: "anna", role: "user", must_change_password: false });   // a re-login after an expiry: the page stays as it is
      runs.relogin = log.splice(0);
      await enterApp({ name: "boss", role: "admin", must_change_password: false });  // another person on the same page: a clean start
      runs.other = log.splice(0);
      auth.session = null; auth.booted = false;
      await enterApp({ name: "boss", role: "admin", must_change_password: false });
      runs.admin = log.splice(0);
      console.log(JSON.stringify({ runs, booted, appShown: auth.appShown }));
    """)
    r = out["runs"]
    assert r["forced"] == ["apply:anna", 'card:{"mustChange":true}'] and out["booted"] == 2 and out["appShown"] is True
    assert r["user"] == ["apply:anna", "account:anna", "hide", "bootstrap"] and r["relogin"] == ["apply:anna", "account:anna", "hide"] and r["other"] == ["reload"]
    assert r["admin"] == ["apply:boss", "account:boss", "hide", "bootstrap", "users"]


@needs_node
def test_login_card_makes_the_page_below_inert_and_gives_it_back():
    stubs = """
const els = [{ inert: false, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }, { inert: false, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }];
const document = { querySelectorAll: sel => (sel.includes(".topnav") ? els : []) };
"""
    out = run_node(stubs, ["setAppInert"], """
      setAppInert(true); const on = els.map(e => [e.inert, e.attrs["aria-hidden"]]);
      setAppInert(false); const off = els.map(e => [e.inert, e.attrs["aria-hidden"] || null]);
      console.log(JSON.stringify({ on, off }));
    """)
    assert out == {"on": [[True, "true"], [True, "true"]], "off": [[False, None], [False, None]]}
    assert re.search(r'querySelectorAll\("\.skip, \.topnav, #main"\)', extract_function(SCRIPT, "setAppInert"))   # skip link, header and the whole page body


def test_escape_and_keys_in_the_login_card_do_not_reach_the_dialog_handler_of_the_page():
    assert re.search(r'login_view\.addEventListener\("keydown", event => event\.stopPropagation\(\)\)', SCRIPT)
    assert 'document.getElementById("modal_user").addEventListener("keydown"' in SCRIPT and 'document.getElementById("modal_confirm").addEventListener("keydown"' in SCRIPT


def test_the_new_script_code_never_writes_innerHTML_and_every_interpolated_value_of_the_html_builders_is_escaped_or_numeric():
    section = SCRIPT[SCRIPT.index("// ===== Sign-in (0.8.0) ====="):SCRIPT.rindex("startPage();")]
    assert "innerHTML" not in section and "insertAdjacent" not in section and "document.write" not in section and "outerHTML" not in section
    # the two builders that make markup (the users table): each `${...}` is esc(...), Number(...), a fixed button text or a piece built by the same functions
    allowed = re.compile(r"^(esc\(.*\)|Number\(.*\)|id|guard|shown|head|emergency|rows|userRowActions\(user, own\)|"
                         r'user\.is_active \? "(Vypnúť|Zapnúť)" : "(Vypnúť|Zapnúť)"|user\.role === "admin" \? guard : ""|'
                         r'user\.role === "admin" \? "Urobiť používateľom" : "Urobiť správcom")$')
    for name in ("userRowActions", "usersTableHtml"):
        code = extract_function(SCRIPT, name)
        expressions = re.findall(r"\$\{((?:[^{}]|\{[^{}]*\})*)\}", code)
        assert expressions, name
        for expression in expressions:
            assert allowed.match(expression.strip()), (name, expression)


def test_user_text_is_only_ever_written_with_textContent_in_the_chip_dialogs_and_the_account_card():
    for name, needles in {"applySession": ["user_chip_name.textContent", "user_chip_avatar.textContent"], "renderAccount": ["account_info.textContent"],
                          "showUserResult": ["user_result_name.textContent", "user_result_pw.textContent"], "openUserDialog": ["user_for_name.textContent"],
                          "askConfirm": ["confirm_title.textContent", "confirm_text.textContent"]}.items():
        code = extract_function(SCRIPT, name)
        assert all(n in code for n in needles), name


@needs_node
def test_a_401_during_the_forced_change_leaves_the_change_pane_but_parallel_401s_still_prompt_once():
    out = run_node(API_STUBS + "const login_card = { setAttribute() {} };", ["auth", "apiFetch", "onAuthLost", "setLoginMode"], """
      nextStatus = 401;
      setLoginMode("change"); auth.prompting = true;          // the forced change is open and its session is gone
      await apiFetch("/auth/password");
      const afterChange = promptCount;
      setLoginMode("login");                                  // showLoginCard (stubbed here) would have done this: now an ordinary card
      await Promise.all([apiFetch("/a"), apiFetch("/b")]);
      console.log(JSON.stringify({ afterChange, later: promptCount }));
    """)
    assert out == {"afterChange": 1, "later": 1}


@needs_node
def test_a_plain_user_is_not_sent_to_a_form_he_cannot_see():
    stubs = "const esc = v => String(v); let auth = { session: null };"
    out = run_node(stubs, ["contextStateHtml"], """
      const cases = {};
      for (const [label, session] of [["unknown", null], ["admin", { role: "admin" }], ["user", { role: "user" }]]) {
        auth.session = session;
        cases[label] = [contextStateHtml("missing", false, false), contextStateHtml("missing", true, false), contextStateHtml("missing", true, true)];
      }
      console.log(JSON.stringify(cases));
    """)
    for label in ("unknown", "admin"):
        assert "goToEvidence('auta')" in out[label][0] and "goToEvidence('vodici')" in out[label][1] and "startNewPlanFromContext" in out[label][2]
    assert "<button" not in out["user"][0] and "Požiadaj správcu" in out["user"][0] and "<button" not in out["user"][1] and "Požiadaj správcu" in out["user"][1]
    assert "startNewPlanFromContext" in out["user"][2]       # a plan is the user's own work


ADDENDUM_STUBS = API_STUBS + """
function onMustChangeSeen() {}
const login_card = { setAttribute() {} };
"""


@needs_node
def test_429_anywhere_is_a_plain_error_and_the_forced_change_403_opens_the_change_step_without_an_error_line():
    stubs = ADDENDUM_STUBS.replace("function showLoginCard(opts) { promptCount += 1; }", "const cards = []; function showLoginCard(opts) { promptCount += 1; cards.push(opts); }")
    stubs = stubs.replace("return { ok: s < 400, status: s, text: async () => JSON.stringify(b) };", "const r = { ok: s < 400, status: s, text: async () => JSON.stringify(b) }; r.clone = () => ({ text: async () => JSON.stringify(b) }); return r;")
    stubs += "const out = { textContent: '' }; const announced = []; function announce(t, e) { announced.push(t); }\nfunction showFieldErrors() {}\n"
    out = run_node(stubs, API_FUNCS + ["showError"], """
      nextStatus = 429; nextBody = { detail: "Príliš veľa neúspešných pokusov, skús o chvíľu.", retry_after: 1 };
      try { await callApi("/trips"); } catch (e) { showError(e); }
      const afterRate = { prompts: promptCount, announced: announced.slice() };
      nextStatus = 403; nextBody = { detail: "Najprv si zmeň heslo." };
      let e403 = null; try { await callApi("/users"); } catch (e) { e403 = e; showError(e); }
      nextBody = { detail: "Na túto akciu treba oprávnenie správcu." };
      auth.prompting = false; auth.mode = "login"; let eAdmin = null; try { await callApi("/vehicles", "POST", {}); } catch (e) { eAdmin = e; showError(e); }
      console.log(JSON.stringify({ afterRate, cards, announced, mustChange: e403.mustChange === true, session: auth.session, adminMust: eAdmin.mustChange === true }));
    """)
    assert out["afterRate"] == {"prompts": 0, "announced": ["Chyba 429: Príliš veľa neúspešných pokusov, skús o chvíľu."]}      # a rate limit is no login state
    assert out["cards"] == [{"mustChange": True}] and out["mustChange"] is True and out["session"] == {"must_change_password": True}
    assert out["announced"] == ["Chyba 429: Príliš veľa neúspešných pokusov, skús o chvíľu.", "Chyba 403: Na túto akciu treba oprávnenie správcu."]   # the forced-change 403 itself says nothing; a role 403 does
    assert out["adminMust"] is False


@needs_node
def test_a_429_of_the_password_change_shows_the_sentence_and_keeps_the_button_waiting_for_the_seconds():
    out = run_node(FORCED_STUBS + "function setTimeout(fn, ms) { return 1; }\n", FORCED_FUNCS, """
      auth.session = { name: "anna", must_change_password: true };
      reply = { status: 429, body: { detail: "Prihlásenie je dočasne zamknuté, skús o 30 s.", retry_after: 30 } };
      change_current.value = "old"; change_new.value = "n".repeat(16); change_repeat.value = "n".repeat(16);
      const timers = [];
      await submitForcedChange({ preventDefault() {} });
      const first = { text: change_error.textContent, aria: change_submit.getAttribute("aria-disabled"), retry: auth.retryAfter, sent: sent.length };
      await submitForcedChange({ preventDefault() {} });            // a second Enter while the wait runs: nothing is sent
      console.log(JSON.stringify({ first, sentAfter: sent.length }));
    """)
    assert out["first"] == {"text": "Prihlásenie je dočasne zamknuté, skús o 30 s.", "aria": "true", "retry": 0, "sent": 1} and out["sentAfter"] == 1


@needs_node
def test_after_a_login_the_cookie_is_checked_once_before_the_card_goes_away():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      const runs = {};
      login_name.value = "anna"; login_password.value = "x"; reply = { status: 200, body: { name: "anna", role: "user", must_change_password: false } };
      sessionStatus = 200; sessionBody = { name: "anna", role: "user", must_change_password: false, display_name: "Anna" };
      await submitLogin({ preventDefault() {} });
      runs.ok = { enter: enterCalls.slice(), sessions: sessionCalls.length, pw: login_password.value };
      enterCalls.length = 0; sessionCalls.length = 0; login_password.value = "x"; sessionStatus = 401;        // the cookie was not stored
      await submitLogin({ preventDefault() {} });
      runs.nocookie = { enter: enterCalls.slice(), sessions: sessionCalls.length, err: login_error.textContent, pw: login_password.value, shake: login_card.cls.has("shake") };
      sessionStatus = 503; sessionCalls.length = 0;
      await submitLogin({ preventDefault() {} });
      runs.down = { enter: enterCalls.slice(), sessions: sessionCalls.length, err: login_error.textContent };
      console.log(JSON.stringify(runs));
    """)
    assert out["ok"] == {"enter": ["anna"], "sessions": 1, "pw": ""}
    assert out["nocookie"] == {"enter": [], "sessions": 1, "err": "Prihlásenie sa nepodarilo uložiť. Otvor aplikáciu cez https://… alebo cez adresu servera s portom.", "pw": "x", "shake": False}
    assert out["down"] == {"enter": [], "sessions": 1, "err": "Server neodpovedá. Skús to znova."}      # one check per login, never a loop


@needs_node
def test_a_busy_server_is_a_plain_message_and_the_lock_keeps_its_ring():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "x";
      reply = { status: 429, body: { detail: "Server je zaneprázdnený, skús to za chvíľu.", retry_after: 2, busy: true } };
      await submitLogin({ preventDefault() {} });
      const busy = { err: login_error.textContent, ring: login_wait.cls.has("show"), aria: login_submit.getAttribute("aria-disabled"), wait: auth.wait };
      reply = { status: 429, body: { detail: "Prihlásenie je dočasne zamknuté, skús o 30 s.", retry_after: 30 } };
      await submitLogin({ preventDefault() {} });                  // the next try goes out at once and now meets the lock
      console.log(JSON.stringify({ busy, ringAfterLock: login_wait.cls.has("show"), calls: fetchCalls.length }));
    """)
    assert out["busy"] == {"err": "Server je zaneprázdnený, skús to za chvíľu.", "ring": False, "aria": None, "wait": None}
    assert out["ringAfterLock"] is True and out["calls"] == 2


def test_enclosing_function_recognises_any_indentation():
    text = "      function a() {\n  fetch(1)\n}\n            async function b() {\n fetch(2)\n}\n"
    assert enclosing_function(text, text.index("fetch(1)")) == "a" and enclosing_function(text, text.index("fetch(2)")) == "b"
    assert re.search(r"^ {6}async function onNotAdmin\(", SCRIPT, re.M)
