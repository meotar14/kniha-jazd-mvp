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
