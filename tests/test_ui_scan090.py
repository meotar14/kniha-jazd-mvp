"""0.9.0 page: receipt scan in the NEW-refuel dialog (node, fake DOM, no browser, no network).

Functions are cut out of the page by name; the fake DOM (tests/ui_fakedom.py) throws when markup is built from text.
Step A: the feature switch, the button, the hidden file input and the privacy sentence.
"""
import json
import re

from ui_fakedom import FAKE_DOM_JS
from ui_helpers import INDEX_HTML, extract_const, extract_function, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()

SENTENCE = ("Bloček sa odošle do Mistral AI ({host}) na prečítanie a v aplikácii sa neukladá. Môže obsahovať číslo karty alebo meno. "
            "Uchovávanie určuje nastavenie tvojho účtu u Mistralu.")


def scan_funcs():
    return sorted(set(re.findall(r"function (\w*[sS]can\w*)\(", SCRIPT)))


BASE_STUBS = FAKE_DOM_JS + """
buildRefuelDialog();
const auth = { session: { role: "admin", name: "x", features: { scan: true, scan_host: "api.mistral.ai" } }, prompting: false, appShown: true, roleChanged: false };
let allPlansCache = [{ id: 7, vehicle_id: 1, year: 2026, month: 12 }];
let activeModalId = "modal_refuel";
const announced = []; function announce(t, e) { announced.push(t); }
let loginCards = 0; function showLoginCard() { loginCards += 1; }
function onMustChange() {} async function onNotAdmin() {}
const out = { textContent: "" };
"""


def run(scenario, extra_stubs="", names=None):
    funcs = ["apiFetch", "onAuthLost", "readApiPayload", "runGuarded", "focusSnapshot", "giveFocusBack", "clearFieldMarks"] + (names or []) + scan_funcs()
    funcs = list(dict.fromkeys(funcs))
    consts = [c for c in ("SCAN", "scan") if extract_const(SCRIPT, c)]
    return run_node(BASE_STUBS + extra_stubs, funcs + consts, scenario)


# ------------------------------------------------------------------ A: feature switch, button, file input, sentence

def snapshot():
    return "JSON.stringify(document.body.all().map(n => n.id).filter(Boolean))"


@needs_node
def test_scan_off_no_scan_element_and_dialog_identical():
    for features in ('{ scan: false }', "undefined"):
        out = run(f"""
          auth.session.features = {features};
          const before = {snapshot()}; const kids = document.getElementById("modal_refuel").all().length;
          syncScanFeature();
          console.log(JSON.stringify({{ same: before === {snapshot()}, kids: kids === document.getElementById("modal_refuel").all().length,
            scanIds: document.body.all().filter(n => /scan/i.test(n.id) || /scan/i.test(n.className)).length }}));
        """)
        assert out == {"same": True, "kids": True, "scanIds": 0}, features


@needs_node
def test_scan_on_shows_button_hidden_file_input_without_capture_and_the_sentence_for_both_roles():
    for role in ("admin", "user"):
        out = run(f"""
          auth.session.role = "{role}";
          syncScanFeature();
          const btn = document.getElementById("scan_btn"), file = document.getElementById("scan_file"), note = document.getElementById("scan_note");
          console.log(JSON.stringify({{ btn: btn.textContent, btnType: btn.type, file: [file.type, file.accept, file.hasAttribute("capture"), file.hidden || file.style.display === "none"],
            note: note.textContent, inDialog: document.getElementById("modal_refuel").contains(btn) }}));
        """)
        assert out["btn"] == "Odfotiť alebo nahrať bloček" and out["btnType"] == "button"
        assert out["file"] == ["file", "image/jpeg,image/png,image/webp,application/pdf", False, True]
        assert out["note"] == SENTENCE.format(host="api.mistral.ai")
        assert out["inDialog"] is True


@needs_node
def test_sentence_uses_the_eu_host_and_never_markup_from_a_hostile_host():
    out = run("""
      auth.session.features = { scan: true, scan_host: "api.eu.mistral.ai" };
      syncScanFeature();
      const eu = document.getElementById("scan_note").textContent;
      auth.session.features = { scan: true, scan_host: '<img src=x onerror=alert(1)>' };
      syncScanFeature();
      const bad = document.getElementById("scan_note");
      console.log(JSON.stringify({ eu, bad: bad.textContent, imgs: document.body.byTag("img").length }));
    """)
    assert out["eu"] == SENTENCE.format(host="api.eu.mistral.ai")
    assert "<" not in out["bad"] and "onerror" not in out["bad"] and out["imgs"] == 0
    assert out["bad"].startswith("Bloček sa odošle do Mistral AI na prečítanie")


@needs_node
def test_switching_the_feature_off_removes_everything_and_puts_the_fields_back():
    out = run("""
      const card = document.getElementById("modal_refuel").children[0];
      const order = () => card.children.map(c => c.id || c.tagName).join(",");
      const before = order();
      syncScanFeature();
      const during = order();
      auth.session.features = { scan: false };
      syncScanFeature();
      console.log(JSON.stringify({ before, during, after: order(), fieldsKept: !!document.getElementById("r_liters") && document.getElementById("r_save").isConnected }));
    """)
    assert out["during"] != out["before"] and out["after"] == out["before"] and out["fieldsKept"]


@needs_node
def test_the_button_opens_the_file_picker_and_a_chosen_file_goes_to_scanreceipt():
    out = run("""
      let opened = 0, got = null;
      syncScanFeature();
      scanReceipt = async f => { got = f; };
      document.getElementById("scan_file").click = () => { opened += 1; };
      document.getElementById("scan_btn").click();
      const input = document.getElementById("scan_file");
      input.files = [{ name: "a.jpg", type: "image/jpeg", size: 10 }];
      input.dispatch("change");
      console.log(JSON.stringify({ opened, got: got && got.name, cleared: input.value === "" }));
    """)
    assert out == {"opened": 1, "got": "a.jpg", "cleared": True}


@needs_node
def test_apply_session_syncs_the_scan_switch_and_the_login_answer_features_are_kept():
    out = run("""
      const user_chip_name = mk("span", "user_chip_name"), user_chip_role = mk("span", "user_chip_role"), user_chip_avatar = mk("span", "user_chip_avatar"), user_chip = mk("div", "user_chip");
      document.body.setAttribute = () => {};
      auth.session = { role: "user", name: "n", display_name: "N", features: { scan: true, scan_host: "api.mistral.ai" } };   // enterApp stores the session, then applies it
      applySession(auth.session);
      console.log(JSON.stringify({ btn: !!document.getElementById("scan_btn") }));
    """, names=["applySession", "roleLabel"])
    assert out == {"btn": True}
    assert re.search(r"payload\.features", extract_function(SCRIPT, "submitLogin") or "")


def test_the_edit_refuel_form_and_the_static_dialog_markup_know_nothing_about_the_scan():
    modal = HTML[HTML.index('id="modal_refuel"'):HTML.index('id="modal_plan"')]
    assert "scan" not in modal.lower()
    edit = extract_function(SCRIPT, "editRefuel") or ""
    assert edit and "scan" not in edit.lower()
    assert "scan" not in extract_const(SCRIPT, "FIELD_INPUTS").lower()


def test_scan_code_never_builds_markup_from_text_and_never_logs_or_stores():
    code = "\n".join(extract_function(SCRIPT, n) for n in scan_funcs())
    for banned in ("innerHTML", "insertAdjacentHTML", "outerHTML", "localStorage", "sessionStorage", "console.", "alert(", "confirm(", "prompt(", "callApi(", "FormData", "show("):
        assert banned not in code, banned
