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
API_FUNCS = ["auth", "apiFetch", "onAuthLost", "readApiPayload", "apiErrorText", "apiFailure", "validationDetailText", "callApi"]


def enclosing_function(text, pos):
    """Name of the last top-level `function name(` that starts before pos."""
    names = [m for m in re.finditer(r"^ {6}(?:async )?function (\w+)\(", text, re.M) if m.start() < pos]
    return names[-1].group(1) if names else None


def test_every_raw_fetch_sits_in_one_of_the_allowed_functions():
    # callApi and the three uploads go through apiFetch; only the wrapper, the session check, the login, the logout and the download guard fetch directly
    allowed = {"apiFetch", "startPage", "submitLogin", "signOut", "sessionIsValid"}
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
}
const focusLog = [];
const dom = {};
for (const id of %s) { dom[id] = new El(id); globalThis[id] = dom[id]; }
const document = { getElementById: id => dom[id] || null, activeElement: null, querySelectorAll: () => [], body: new El("body"), documentElement: new El("html") };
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


LOGIN_FUNCS = ["auth", "LOGIN_LIMITS", "readApiPayload", "loginProblem", "setLoginBusy", "startLoginWait", "stopLoginWait", "tickLoginWait", "submitLogin"]
LOGIN_STUBS = DOM + """
let reply = null, hang = false, enterCalls = [], fetchCalls = [];
async function fetch(path, cfg) {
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
    assert out["start"]["num"] == "60" and out["start"]["hint"] == "Prihlásenie je dočasne zamknuté, skús o 60 s." and out["start"]["shown"] and out["start"]["aria"] == "true"
    assert out["start"]["announce"] == "Prihlásenie je dočasne zamknuté, skús o 60 s."
    assert out["half"]["num"] == "30" and out["half"]["hint"] == "Prihlásenie je dočasne zamknuté, skús o 30 s." and out["half"]["announce"] == out["start"]["announce"]   # announced once
    assert out["half"]["ring"] != out["start"]["ring"]
    assert out["end"] == {"shown": False, "aria": None, "wait": None}


@needs_node
def test_a_submit_during_the_wait_is_ignored():
    out = run_node(LOGIN_STUBS, LOGIN_FUNCS, """
      login_name.value = "anna"; login_password.value = "x";
      reply = { status: 429, body: { retry_after: 20 } };
      await submitLogin({ preventDefault() {} });
      await submitLogin({ preventDefault() {} });
      console.log(JSON.stringify({ calls: fetchCalls.length }));
    """)
    assert out["calls"] == 1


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


FORCED_FUNCS = ["auth", "readApiPayload", "apiFetch", "changeOwnPassword", "submitForcedChange"]
FORCED_STUBS = DOM + """
let reply = null, sent = [], enterCalls = [];
async function fetch(path, cfg) { sent.push({ path, body: JSON.parse(cfg.body) }); return { ok: reply.status < 400, status: reply.status, text: async () => JSON.stringify(reply.body || {}) }; }
async function enterApp(s) { enterCalls.push(s); }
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


@needs_node
def test_sign_out_posts_the_logout_and_reloads_even_when_the_request_fails():
    out = run_node(CHIP_STUBS, ["signOut"], """
      await signOut();
      const first = { posted: posted.slice(), reloads: reloads.length };
      logoutFails = true; await signOut();
      console.log(JSON.stringify({ first, reloads: reloads.length }));
    """)
    assert out == {"first": {"posted": ["/auth/logout POST"], "reloads": 1}, "reloads": 2}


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
