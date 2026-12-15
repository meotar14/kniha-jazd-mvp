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
function mkEl(id) { return { id, value: "", textContent: "", attrs: {}, classList: { add() {}, remove() {}, toggle() {} }, isConnected: true,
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
