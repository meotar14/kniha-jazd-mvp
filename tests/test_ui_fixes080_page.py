"""0.8.0 FIXES-PAGE: defects found by the own test of 0.7.0 (restore card, CSV result, bulk delete, field errors, selection, focus, new plan, start errors).

Node/static checks like the other test_ui_* files: functions are cut out of the page by name and run with stubs; layout is checked in headless Chromium by hand (see the report), not here.
"""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()


def _tag(element_id):
    m = re.search(rf"<[a-z]+[^>]*\bid=\"{element_id}\"[^>]*>", HTML)
    assert m, element_id
    return m.group(0)


# ---------------------------------------------------------------- Y1: restore card

def test_full_restore_checkbox_is_off_by_default():
    assert "checked" not in _tag("backup_replace")


def test_red_warning_next_to_the_restore_button():
    m = re.search(r'<p class="warn-danger"[^>]*>Úplná obnova zmaže všetky aktuálne dáta a nahradí ich súborom\.</p>\s*<button[^>]*importBackupJson\(\)', HTML)
    assert m, "the red warning must stand right before the restore button"
    assert re.search(r"\.warn-danger\s*\{[^}]*color:\s*var\(--danger\)", HTML)


def test_backup_and_logo_file_inputs_have_a_visible_label():
    # a plain label of the field (the picker button next to it keeps its own text "Vybrať súbor")
    assert '<label for="backup_import_file">Súbor zálohy (JSON)</label>' in HTML
    assert '<label for="s_logo_file">Súbor s logom</label>' in HTML


def test_replace_option_says_what_it_really_does():
    label = re.search(r'<label>\s*<input id="backup_replace"[^>]*/>\s*([^<]*)</label>', HTML).group(1).strip()
    # backup.py: ticking every section + this box wipes everything; with fewer sections only trips and refuels of the plans in the file are replaced
    # round 1: the label no longer promises a merge (that was false with all eight sections); the line under it follows the selection (test_ui_round1_080.py)
    assert "jazdy a tankovania" in label.lower(), label
    assert "Úplná obnova vybraných sekcií" not in HTML
    hint = re.search(r'id="backup_restore_hint">([^<]*)<', HTML).group(1)
    assert "iba jazdy a tankovania" in hint and "zlúčia" in hint, hint


@needs_node
def test_restore_result_names_sections_in_slovak_and_never_says_sekcie_vsetky_sekcie():
    def pretty(d):
        return run_node("", ["tripsWord", "formatNumberSk", "backupSectionsSk", "prettyLog"], f"console.log(JSON.stringify(prettyLog({json.dumps(d)})));")
    base = {"imported": True, "vehicles": 1, "drivers": 2, "customers": 3, "month_plans": 4, "trips": 5, "refuels": 6, "holidays": 7}
    full = pretty({**base, "mode": "replace_all"})
    assert full.startswith("Úplná obnova: všetky sekcie."), full
    assert "sekcie všetky" not in full
    part = pretty({**base, "mode": "replace_selected", "sections": ["settings", "drivers", "month_plans", "trips", "refuels"]})
    assert part.startswith("Obnova vybraných sekcií: Nastavenia, Vodiči, Plány mesiacov, Jazdy, Tankovania."), part
    merge = pretty({**base, "mode": "merge", "sections": ["vehicles", "customers", "holidays"]})
    assert merge.startswith("Doplnenie/aktualizácia: Autá, Zákazníci, Sviatky."), merge
    for key in ("settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays"):
        assert key not in " ".join(w for w in (full + part + merge).replace(".", " ").replace(",", " ").split()), key


@needs_node
def test_server_error_about_missing_sections_uses_slovak_names():
    out = run_node("", ["tripsWord", "backupSectionsSk", "apiErrorText", "validationDetailText", "validationItemText", "fieldLabelSk"], """
      const payload = { detail: "Úplné obnovenie vyžaduje kompletnú zálohu. Chýbajúce sekcie: settings, month_plans, trips. Nič sa nezmenilo." };
      console.log(JSON.stringify(apiErrorText(400, payload)));""")
    assert "Chýbajúce sekcie: Nastavenia, Plány mesiacov, Jazdy." in out and "settings" not in out and "month_plans" not in out, out


def test_confirm_text_of_a_partial_replace_matches_backup_py():
    assert "Jazdy a tankovania plánov zo súboru sa nahradia, ostatné vybrané sekcie sa zlúčia." in SCRIPT


# ---------------------------------------------------------------- Y2: CSV import result

def _pretty(data):
    out = run_node("", ["tripsWord", "formatNumberSk", "backupSectionsSk", "prettyLog"], f"console.log(JSON.stringify(prettyLog({json.dumps(data)})));")
    return out


CSV_COUNTS = "Import dokončený: vytvorené 3, aktualizované 1, chybné 2."


def _csv(errors, **extra):
    return {"created": 3, "updated": 1, "failed": 2, "detected_columns": ["a"], "used_mapping": {}, "errors": errors, **extra}


@needs_node
def test_further_count_uses_problem_rows_not_entries():
    # row 6 has two reasons (two entries); five entries show rows 2..6, one more row (7) is left: "a ďalších 1", not 7 - 5 = 2
    errors = [{"row": r, "reason": f"dôvod {r}"} for r in (2, 3, 4, 5, 6)] + [{"row": 6, "reason": "druhý dôvod"}, {"row": 7, "reason": "dôvod 7"}]
    text = _pretty(_csv(errors, problem_rows=6, errors_total=7))
    assert text.endswith("riadok 6: dôvod 6 a ďalších 1."), text


@needs_node
def test_further_count_when_the_server_lists_only_the_first_hundred_entries():
    errors = [{"row": r, "reason": "x"} for r in range(2, 102)]
    text = _pretty(_csv(errors, problem_rows=1000, errors_total=1000))
    assert text.endswith(" a ďalších 995."), text   # 1000 rows with a problem, 5 of them shown


@needs_node
def test_without_problem_rows_the_old_count_stays_and_a_repeated_row_is_not_counted_twice_when_shown():
    errors = [{"row": i + 2, "reason": f"dôvod {i}"} for i in range(7)]
    assert _pretty(_csv(errors)).endswith("riadok 6: dôvod 4 a ďalších 2.")
    # problem_rows equal to the shown rows: no "a ďalších"
    text = _pretty(_csv([{"row": 2, "reason": "a"}, {"row": 2, "reason": "b"}], problem_rows=1, errors_total=2))
    assert text == CSV_COUNTS + " Riadky s problémom: riadok 2: a; riadok 2: b.", text


STATUS_STUBS = """
function mkCls() { const set = new Set(); return { set, add(...c) { c.forEach(x => set.add(x)); }, remove(...c) { c.forEach(x => set.delete(x)); }, toggle(c, v) { v ? set.add(c) : set.delete(c); } }; }
const action_bar = { classList: mkCls() };
const action_status = { textContent: "", classList: mkCls(), setAttribute() {} };
const out = { textContent: "" };
let statusTimer = null, activeModalId = null;
const STATUS_RESULT_MS = 6000;
const timerLog = [];
const setTimeout = (fn, ms) => { timerLog.push(ms); return { fn }; };
const clearTimeout = () => {};
"""


@needs_node
def test_a_csv_result_with_problems_stays_until_dismissed_and_the_log_keeps_it():
    out = run_node(STATUS_STUBS, ["tripsWord", "formatNumberSk", "backupSectionsSk", "prettyLog", "plainMessage", "announce", "trackStatus", "clearStatus", "show"], f"""
      show({json.dumps(_csv([{"row": 3, "reason": "chýba názov alebo adresa"}], problem_rows=1, errors_total=1))});
      const withProblems = {{ timer: statusTimer, timers: timerLog.slice(), shown: action_bar.classList.set.has("show"), log: out.textContent, text: action_status.textContent }};
      timerLog.length = 0;
      show({json.dumps({"created": 3, "updated": 0, "failed": 0, "detected_columns": [], "used_mapping": {}, "errors": []})});
      const clean = {{ timers: timerLog.slice() }};
      console.log(JSON.stringify({{ withProblems, clean }}));
    """)
    wp = out["withProblems"]
    assert wp["timer"] is None and 6000 not in wp["timers"] and wp["shown"] is True, wp
    assert "riadok 3: chýba názov alebo adresa" in wp["log"] and wp["log"] == wp["text"]
    assert out["clean"]["timers"] == [6000]   # a clean import still goes away by itself


# ---------------------------------------------------------------- Y3: bulk delete messages

def _bulk_message(result_js):
    return run_node("", ["bulkDeleteMessage"], f"console.log(JSON.stringify(bulkDeleteMessage({result_js})));")


@needs_node
def test_bulk_delete_always_says_how_many_were_deleted():
    assert _bulk_message("{deleted: 3}") == "Zmazané: 3."
    assert _bulk_message("{deleted: 3, skipped: []}") == "Zmazané: 3."
    assert _bulk_message("{deleted: 0}") == "Zmazané: 0."
    assert _bulk_message('{deleted: 2, skipped: [{id: 5, reason: "používa sa v jazdách"}]}') == "Zmazané: 2. Preskočené: 1 (používa sa v jazdách)."
    assert _bulk_message("{deleted: true}") == {"deleted": True}   # not a count: handed on unchanged


MSG_STUBS = """
const selectedIds = { vehicles: new Set(), drivers: new Set(), customers: new Set(), plans: new Set(), trips: new Set(), refuels: new Set() };
let vehiclesCache = [], driversCache = [], customersCache = [], plansCache = [{id: 1}, {id: 2}], tripsCache = [{id: 1}, {id: 2}], refuelsCache = [{id: 1}, {id: 2}];
let line = "";                                             // what the status line says now
let reply = { deleted: 2 };
function confirm() { return true; }
function show(data) { line = typeof data === "string" ? data : "Hotovo."; }
function clearStatus() { line = ""; }                      // the reload of a list can clear the line (the context plan changes)
function showError(e) { line = "CHYBA " + (typeof e === "string" ? e : e.message); }
function clearRefuelsView() {}
async function callApi() { return reply; }
async function loadMonthPlans() { clearStatus(); } async function loadTripsFiltered() { clearStatus(); } async function loadRefuelsByMonth() { clearStatus(); }
"""


@needs_node
@pytest.mark.parametrize("fn,key", [("bulkDeletePlans", "plans"), ("bulkDeleteTrips", "trips"), ("bulkDeleteRefuels", "refuels")])
def test_bulk_delete_of_plans_trips_and_refuels_shows_the_count_after_the_list_reload(fn, key):
    out = run_node(MSG_STUBS, ["pruneSelectionToRows", "prepareBulkDelete", "bulkDeleteMessage", fn], f"""
      selectedIds.{key}.add(1); selectedIds.{key}.add(2);
      await {fn}();
      console.log(JSON.stringify({{ line }}));
    """)
    # round 2 V6: the plans' line also says that their trips and refuels went with them; trips and refuels keep the plain count
    assert out == {"line": "Zmazané: 2 plány (aj s jazdami a tankovaniami)." if key == "plans" else "Zmazané: 2."}, out


# ---------------------------------------------------------------- Y4: field errors for 400/404/409, English leftovers, client check of the odometer

from test_ui_polish066 import DOM_STUBS, FIELD_FUNCS   # the fake DOM and the cut-out functions of the 0.6.6 field-error tests

NET = "Spojenie so serverom zlyhalo."
SERVER = "Server vrátil chybu, skús to znova."


def _field(form, status, detail, ids, extra=""):
    out = run_node(DOM_STUBS + "\nfunction parseIntegerFieldStub() {}\n", FIELD_FUNCS + ["backupSectionsSk"], f"""
      addInputs({', '.join(json.dumps(i) for i in ids)});
      nextResponse = {{ status: {status}, body: {{ detail: {json.dumps(detail)} }} }};
      try {{ await callApi("/x", "POST", {{}}); }} catch (e) {{ showError(e, {json.dumps(form)}); }}
      {extra}
      console.log(JSON.stringify({{ marked: marked(), notes: notes(), focus: focusLog, banner: out.textContent, announced }}));
    """)
    return out


@needs_node
@pytest.mark.parametrize("form,status,detail,ids,field,note", [
    ("vehicle", 409, "Vozidlo so ŠPZ AB123CD už existuje", ["v_plate", "v_model"], "v_plate", "Vozidlo so ŠPZ AB123CD už existuje"),
    ("editVehicle", 409, "Vozidlo so ŠPZ AB123CD už existuje", ["edit_plate_number"], "edit_plate_number", "Vozidlo so ŠPZ AB123CD už existuje"),
    ("driver", 409, "Vodič s číslom preukazu 123456 už existuje", ["d_name", "d_lic"], "d_lic", "Vodič s číslom preukazu 123456 už existuje"),
    ("refuel", 400, "Natankované litre presahujú kapacitu nádrže (50 l)", ["r_liters", "r_date"], "r_liters", "Natankované litre presahujú kapacitu nádrže (50 l)"),
    ("plan", 400, "Konečný stav tachometra nesmie byť nižší ako začiatočný stav", ["m_start", "m_end"], "m_end", "Konečný stav tachometra nesmie byť nižší ako začiatočný stav"),
    ("plan", 400, "Začiatočný stav tachometra je povinný, ak pre vozidlo neexistuje plán na predchádzajúci mesiac", ["m_start", "m_end"], "m_start", None),
    ("trip", 400, "Dátum do nesmie byť skôr ako dátum jazdy", ["t_date", "t_date_to"], "t_date_to", None),
    ("plan", 409, "Plán pre vozidlo na 12/2026 už existuje", ["m_year", "m_month"], "m_month", None),
    ("refuel", 404, "Pre vybrané vozidlo a dátum tankovania sa nenašiel mesačný plán", ["r_vehicle", "r_date"], "r_date", None),
])
def test_400_404_409_named_field_is_marked_without_the_status_prefix(form, status, detail, ids, field, note):
    out = _field(form, status, detail, ids)
    assert out["marked"] == [field], out
    assert out["notes"] == [[f"fe_{field}", detail]], out
    assert out["focus"] == [field]
    assert out["banner"] == detail and out["announced"] == [[detail, True]], out   # no "Chyba 409:" in front


@needs_node
def test_a_409_that_names_no_field_goes_to_the_message_line_only_and_without_the_prefix():
    out = _field("vehicle", 409, "Vozidlo sa nepodarilo uložiť, koliduje s existujúcimi údajmi", ["v_plate"])
    assert out["marked"] == [] and out["notes"] == [] and out["focus"] == []
    assert out["announced"] == [["Vozidlo sa nepodarilo uložiť, koliduje s existujúcimi údajmi", True]]


@needs_node
def test_other_statuses_keep_the_status_prefix():
    out = _field("vehicle", 503, "Server je dočasne nedostupný, skús to znova.", ["v_plate"])
    assert out["banner"] == "Chyba 503: Server je dočasne nedostupný, skús to znova."
    out = _field("vehicle", 413, "Súbor je príliš veľký", ["v_plate"])
    assert out["banner"] == "Chyba 413: Súbor je príliš veľký"


@needs_node
def test_english_leftovers_become_slovak_sentences():
    out = run_node(DOM_STUBS, FIELD_FUNCS + ["backupSectionsSk"], f"""
      const texts = [];
      nextResponse = {{ status: 500, body: "Internal Server Error" }};
      try {{ await callApi("/x"); }} catch (e) {{ texts.push(e.message); showError(e); }}
      nextResponse = {{ status: 500, body: {{ detail: "Internal Server Error" }} }};
      try {{ await callApi("/x"); }} catch (e) {{ texts.push(e.message); }}
      for (const raw of ["Failed to fetch", "Load failed", "NetworkError when attempting to fetch resource."]) {{ showError(new Error(raw)); texts.push(out.textContent); }}
      showError("Failed to fetch"); texts.push(out.textContent);
      console.log(JSON.stringify(texts));
    """)
    assert out[0] == f"Chyba 500: {SERVER}" and out[1] == f"Chyba 500: {SERVER}", out
    assert out[2:] == [NET, NET, NET, NET], out


@needs_node
def test_a_rejected_fetch_becomes_a_slovak_error_with_no_status():
    out = run_node(DOM_STUBS, FIELD_FUNCS, """
      fetch = async () => { throw new TypeError("Failed to fetch"); };
      let got = null;
      try { await apiFetch("/x"); } catch (e) { got = { message: e.message, status: e.status ?? null, network: e.network === true }; }
      console.log(JSON.stringify(got));
    """)
    assert out == {"message": NET, "status": None, "network": True}, out


@needs_node
@pytest.mark.parametrize("field_id,text,label", [("m_start", "12.5", "Začiatočný stav tachometra"), ("edit_plan_end", "7,5", "Konečný stav tachometra")])
def test_client_check_of_an_odometer_gets_a_field_mark(field_id, text, label):
    form = "editPlan" if field_id.startswith("edit_") else "plan"
    out = run_node(DOM_STUBS, FIELD_FUNCS + ["parseIntegerField"], f"""
      addInputs({json.dumps(field_id)});
      try {{ parseIntegerField({json.dumps(text)}, {json.dumps(label)}, {{ required: false, field: {json.dumps(field_id)} }}); }} catch (e) {{ showError(e, {json.dumps(form)}); }}
      console.log(JSON.stringify({{ marked: marked(), notes: notes(), focus: focusLog, banner: out.textContent }}));
    """)
    message = f"{label} musí byť celé číslo."
    assert out == {"marked": [field_id], "notes": [[f"fe_{field_id}", message]], "focus": [field_id], "banner": message}, out


def test_both_plan_forms_pass_the_input_to_the_number_check():
    assert 'parseIntegerField(m_start.value, "Začiatočný stav tachometra", { required: false, field: "m_start" })' in SCRIPT
    assert 'parseIntegerField(m_end.value, "Konečný stav tachometra", { required: false, field: "m_end" })' in SCRIPT
    assert '"Začiatočný stav tachometra", { required: false, field: "edit_plan_start" })' in SCRIPT
    assert '"Konečný stav tachometra", { required: false, field: "edit_plan_end" })' in SCRIPT


@needs_node
def test_estimate_failure_text_still_knows_a_404_without_the_prefix():
    out = run_node("", ["estimateFailureText"], """
      const e404 = new Error("Adresa sa nenašla: X"); e404.status = 404;
      const e502 = new Error("Služba nie je dostupná"); e502.status = 502;
      console.log(JSON.stringify([estimateFailureText(e404), estimateFailureText(e502), estimateFailureText(new Error("Chyba 404: x"))]));""")
    assert "nenašla" in out[0] and "nie je dostupný" in out[1] and "nenašla" in out[2], out


# ---------------------------------------------------------------- Y5: select all, counters outside the collapsed block

def test_trips_and_refuels_counters_are_outside_the_collapsed_bulk_block():
    block = re.search(r'<details class="group-menu" id="jazdy_bulk">.*?</details>', HTML, re.S).group(0)
    assert "sel_count_trips" not in block and "sel_count_refuels" not in block
    assert 'id="sel_count_trips"' in HTML and 'id="sel_count_refuels"' in HTML


SEL_STUBS = """
const selectedIds = { vehicles: new Set(), drivers: new Set(), customers: new Set(), plans: new Set(), trips: new Set(), refuels: new Set() };
const lastSelectedRowIndex = { vehicles: null, drivers: null, customers: null, plans: null, trips: null, refuels: null };
const tableIdByEntity = { trips: "trips_table", plans: "plans_table" };
class Box { constructor(id) { this.checked = false; this.indeterminate = false; this.id = id; } getAttribute(k) { return k === "data-id" ? String(this.id) : "trips"; } }
const head = { checked: false, indeterminate: false };
let boxes = [];
const table = { querySelector: s => (s.includes("data-select-all") ? head : null), querySelectorAll: s => boxes };
const count = { textContent: "", getAttribute: () => null };
const document = { getElementById: id => (id === "trips_table" ? table : id === "sel_count_trips" ? count : null), activeElement: null };
function esc(v) { return String(v); }
"""


@needs_node
def test_select_all_ticks_every_shown_row_and_the_header_follows_single_ticks():
    out = run_node(SEL_STUBS, ["updateSelectionCount", "toggleAllSelection", "toggleSelection"], """
      boxes = [new Box(4), new Box(5), new Box(6)];
      toggleAllSelection("trips", true);
      const all = { ids: [...selectedIds.trips], counter: count.textContent, boxes: boxes.map(b => b.checked), head: [head.checked, head.indeterminate] };
      boxes[1].checked = false; toggleSelection("trips", 5, false, 1, null);
      const some = { ids: [...selectedIds.trips], counter: count.textContent, head: [head.checked, head.indeterminate] };
      toggleAllSelection("trips", false);
      const none = { ids: [...selectedIds.trips], counter: count.textContent, boxes: boxes.map(b => b.checked), head: [head.checked, head.indeterminate] };
      console.log(JSON.stringify({ all, some, none }));
    """)
    assert out["all"] == {"ids": [4, 5, 6], "counter": "Vybrané: 3", "boxes": [True, True, True], "head": [True, False]}, out
    assert out["some"] == {"ids": [4, 6], "counter": "Vybrané: 2", "head": [False, True]}, out
    assert out["none"] == {"ids": [], "counter": "Vybrané: 0", "boxes": [False, False, False], "head": [False, False]}, out


@needs_node
def test_every_list_with_bulk_actions_gets_a_select_all_box_in_the_header():
    out = run_node("const selectedIds = { trips: new Set([1, 2]), plans: new Set([1]) };\nfunction esc(v) { return String(v); }\n", ["tableHtml"], """
      const stubs = {};
      globalThis.tripColumnLabel = c => c; globalThis.formatGeneratedPill = v => ""; globalThis.formatPrivatePill = v => ""; globalThis.formatFuelEstimate = () => ""; globalThis.formatDateSk = v => v;
      const rows = [{ id: 1, a: 1 }, { id: 2, a: 2 }];
      const allOn = tableHtml(["a"], rows, null, "trips");
      const partly = tableHtml(["a"], rows, null, "plans");
      const plain = tableHtml(["a"], rows, null, null);
      console.log(JSON.stringify({ allOn, partly, plain }));
    """)
    head_on = re.search(r"<th[^>]*>.*?</th>", out["allOn"]).group(0)
    assert "data-select-all='trips'" in head_on and re.search(r"\schecked\s", head_on) and "Výber" in head_on and "toggleAllSelection(" in head_on, head_on
    head_part = re.search(r"<th[^>]*>.*?</th>", out["partly"]).group(0)
    assert "data-select-all='plans'" in head_part and not re.search(r"\schecked\s", head_part), head_part   # only one of the two rows is ticked
    assert "data-select-all" not in out["plain"] and "Výber" not in out["plain"]


# ---------------------------------------------------------------- Y6: focus after saving a trip, Tab stays in the dialog

FOCUS_STUBS = """
const log = [];
class Node_ { constructor(name, parent = null) { this.name = name; this.parent = parent; this.tabIndex = 0; this.disabled = false; this.offsetParent = {}; this.isConnected = true; }
  contains(n) { while (n) { if (n === this) return true; n = n.parent; } return false; }
  focus() { document.activeElement = this; log.push(this.name); } }
const main = new Node_("main"), modal = new Node_("modal"), save = new Node_("save", modal), first = new Node_("first", modal), other = new Node_("other", modal);
const document = { activeElement: null, getElementById: id => (id === "modal_trip" ? modal : null) };
let activeModalId = "modal_trip";
const auth = { prompting: false };
"""


@needs_node
def test_focus_that_fell_to_the_page_behind_the_dialog_returns_to_the_save_button():
    out = run_node(FOCUS_STUBS, ["keepFocusInDialog"], """
      document.activeElement = main;            // the second click of a double click landed on the disabled button: focus went to #main
      keepFocusInDialog("modal_trip", save);
      const back = { active: document.activeElement.name };
      document.activeElement = other;           // focus on another field of the dialog stays where it is
      keepFocusInDialog("modal_trip", save);
      const stays = document.activeElement.name;
      document.activeElement = null;            // nothing has the focus
      keepFocusInDialog("modal_trip", save);
      const fromNothing = document.activeElement.name;
      document.activeElement = main; auth.prompting = true;   // the login card (a 401 during the save) has the focus: do not pull it away
      keepFocusInDialog("modal_trip", save);
      const behindLogin = document.activeElement.name;
      auth.prompting = false; activeModalId = null;           // the dialog was closed meanwhile
      keepFocusInDialog("modal_trip", save);
      console.log(JSON.stringify({ back, stays, fromNothing, behindLogin, closed: document.activeElement.name }));
    """)
    assert out == {"back": {"active": "save"}, "stays": "other", "fromNothing": "save", "behindLogin": "main", "closed": "main"}, out


def test_create_trip_returns_the_focus_into_the_dialog_after_the_save():
    body = re.search(r"async function createTrip\(\) \{.*?\n      \}\n", SCRIPT, re.S).group(0)
    assert 'keepFocusInDialog("modal_trip", t_save)' in body
    assert body.index("giveFocusBack(t_save, hadFocus)") < body.index('keepFocusInDialog("modal_trip", t_save)')


@needs_node
def test_tab_with_the_focus_outside_the_open_dialog_goes_back_into_it():
    out = run_node(FOCUS_STUBS + """
function modalFocusable(id) { return [first, other, save]; }
const mk = (shift) => ({ key: "Tab", shiftKey: shift, prevented: false, preventDefault() { this.prevented = true; } });
""", ["modalKeydown"], """
      document.activeElement = main;
      const a = mk(false); modalKeydown(a); const forward = { active: document.activeElement.name, prevented: a.prevented };
      document.activeElement = main;
      const b = mk(true); modalKeydown(b); const backward = { active: document.activeElement.name, prevented: b.prevented };
      document.activeElement = other;            // inside, not at an edge: the browser moves the focus itself
      const c = mk(false); modalKeydown(c); const inside = { active: document.activeElement.name, prevented: c.prevented };
      document.activeElement = save;             // last element: wraps to the first
      const d = mk(false); modalKeydown(d); const wrap = { active: document.activeElement.name, prevented: d.prevented };
      console.log(JSON.stringify({ forward, backward, inside, wrap }));
    """)
    assert out == {"forward": {"active": "first", "prevented": True}, "backward": {"active": "save", "prevented": True},
                   "inside": {"active": "other", "prevented": False}, "wrap": {"active": "first", "prevented": True}}, out


# ---------------------------------------------------------------- Y7: "Nový plán" suggests the first free month

def _free(plans, vehicle, year, month):
    return run_node("", ["firstFreePlanMonth"], f"console.log(JSON.stringify(firstFreePlanMonth({json.dumps(plans)}, {vehicle}, {year}, {month})));")


@needs_node
def test_first_free_month_rules():
    plans = [{"vehicle_id": 1, "year": 2026, "month": 11}, {"vehicle_id": 1, "year": 2026, "month": 12}, {"vehicle_id": 2, "year": 2027, "month": 3}]
    assert _free(plans, 1, 2026, 12) == {"year": 2027, "month": 1}   # the context month is taken: the month after the latest plan (December rolls over)
    assert _free(plans, 1, 2026, 11) == {"year": 2027, "month": 1}   # not the first gap before the latest plan: after it
    assert _free(plans, 1, 2027, 2) == {"year": 2027, "month": 2}    # a free context month is kept ("Vytvoriť plán" for an empty month)
    assert _free(plans, 3, 2026, 12) == {"year": 2026, "month": 12}  # a vehicle without plans: the context month
    assert _free(plans, 2, 2027, 3) == {"year": 2027, "month": 4}    # plans of other vehicles do not count
    assert _free([{"vehicle_id": 1, "year": 2100, "month": 12}], 1, 2100, 12) is None   # nothing free any more (the server allows 2020..2100)


PLAN_STUBS = """
let FAKE_MONTH = 6;
const RealDate = Date;
globalThis.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(2031, FAKE_MONTH - 1, 15); } };
const holiday_year = { value: "" }, m_year = { value: "" };
const guideCtx = { vehicleId: 1, year: 2026, month: 12, planId: 9 };
let monthPlanStartTouched = true, monthPlanBaseTouched = true;
const m_vid = { value: "" }, m_month = { value: "" }, m_start = { value: "" }, m_base = { value: "" }, m_end = { value: "" };
let allPlansCache = [{ vehicle_id: 1, year: 2026, month: 11 }, { vehicle_id: 1, year: 2026, month: 12 }, { vehicle_id: 2, year: 2026, month: 5 }];
const said = [];
function announce(t, e) { said.push([t, Boolean(e)]); }
function handleMonthPlanVehicleChange() { applyFreePlanMonth(); }
function openModalById() {}
"""
PLAN_FUNCS = ["defaultYear", "defaultMonth", "firstFreePlanMonth", "applyFreePlanMonth", "startNewPlanFromContext"]


@needs_node
def test_new_plan_form_preselects_the_first_free_month_of_the_chosen_vehicle():
    out = run_node(PLAN_STUBS, PLAN_FUNCS, """
      startNewPlanFromContext();
      const open = [m_vid.value, m_year.value, m_month.value];
      m_vid.value = "2"; handleMonthPlanVehicleChange();                 // another vehicle in the form: its own free month (the context month is free for it)
      const other = [m_year.value, m_month.value];
      m_vid.value = "1"; handleMonthPlanVehicleChange();
      const back = [m_year.value, m_month.value];
      m_month.value = "8"; m_vid.value = "2"; handleMonthPlanVehicleChange();   // the user typed a month: it stays
      const typed = [m_year.value, m_month.value];
      console.log(JSON.stringify({ open, other, back, typed, said }));
    """)
    assert out == {"open": ["1", "2027", "1"], "other": ["2026", "12"], "back": ["2027", "1"], "typed": ["2027", "8"], "said": []}, out


@needs_node
def test_new_plan_form_says_so_when_no_month_is_free():
    out = run_node(PLAN_STUBS, PLAN_FUNCS, """
      allPlansCache = [{ vehicle_id: 1, year: 2100, month: 12 }]; guideCtx.year = 2100; guideCtx.month = 12;
      startNewPlanFromContext();
      console.log(JSON.stringify({ form: [m_year.value, m_month.value], said }));
    """)
    assert out["form"] == ["2100", "12"] and out["said"] == [["Pre toto auto už nie je voľný mesiac (plány sú možné do roku 2100).", True]], out


# ---------------------------------------------------------------- Y10: loaders started from a click report their failure

LOADERS = ["loadMonthPlans", "loadTripsFiltered", "loadRefuelsByMonth", "loadVehicles", "loadVehicleConsumptionSummary", "loadDrivers", "loadCustomers", "loadHolidays"]


def test_no_loader_is_called_bare_from_an_inline_handler():
    for name in LOADERS:
        assert f'onclick="{name}()"' not in HTML, name
        assert f'onclick="safely({name})"' in HTML, name
    # the two loaders that catch their own errors keep their direct handler
    assert 'onclick="loadReport(); refreshMonthView()"' in HTML


@needs_node
def test_safely_shows_the_failure_in_slovak_and_never_throws():
    out = run_node("const shown = [];\nfunction showError(e) { shown.push(String(e && e.message || e)); }\n", ["safely"], """
      let ran = 0;
      await safely(async () => { ran += 1; });
      await safely(async () => { throw new Error("Spojenie so serverom zlyhalo."); });
      await safely(() => { throw new Error("Chyba 422: Rok: hodnota musí byť aspoň 1970."); });
      console.log(JSON.stringify({ ran, shown }));
    """)
    assert out == {"ran": 1, "shown": ["Spojenie so serverom zlyhalo.", "Chyba 422: Rok: hodnota musí byť aspoň 1970."]}, out


@needs_node
def test_a_failing_holiday_year_ends_in_a_message_not_in_a_silent_rejection():
    out = run_node("""
const holiday_year = { value: "99999" }, holidays_table = { innerHTML: "" };
let holidaysCache = [], said = [];
function showError(e) { said.push(String(e.message)); }
function tableHtml() { return ""; }
function render() {}
async function callApi() { const e = new Error("Chyba 422: Hodnota musí byť najviac 2100."); e.status = 422; throw e; }
""", ["safely", "loadHolidays"], """
      await safely(loadHolidays);
      console.log(JSON.stringify(said));
    """)
    assert out == ["Chyba 422: Hodnota musí byť najviac 2100."]


# ---------------------------------------------------------------- Y9: start errors

from test_ui_corrections import CTX_FUNCS, SYNC_STUBS   # the boot stubs of the context tests

CRED_TEXT = "Adresa nesmie obsahovať meno a heslo. Otvor stránku bez nich."


def test_the_page_has_an_empty_icon_so_the_browser_does_not_ask_for_favicon_ico():
    assert HTML.count('<link rel="icon" href="data:," />') == 1
    assert HTML.index('<link rel="icon"') < HTML.index("<style>")


@needs_node
def test_credentials_in_the_address_are_named_before_any_request_is_made():
    out = run_node("""
const calls = [], shown = [];
async function fetch(path) { calls.push(path); return { status: 200 }; }
const document = { baseURI: "http://user:pass@192.168.1.5/ui" };
function initTheme() {}
function showStartError(text) { shown.push(text); }
""", ["urlCredentialsProblem", "startPage"], """
      await startPage();
      const withCredentials = { calls: calls.slice(), shown: shown.slice() };
      document.baseURI = "http://192.168.1.5/ui";
      console.log(JSON.stringify({ withCredentials, plain: urlCredentialsProblem(), noBase: (document.baseURI = "not a url", urlCredentialsProblem()) }));
    """)
    assert out == {"withCredentials": {"calls": [], "shown": [CRED_TEXT]}, "plain": "", "noBase": ""}, out


@needs_node
def test_a_rejected_request_under_a_url_with_credentials_says_so():
    out = run_node(DOM_STUBS + '\ndocument.baseURI = "http://u:p@host/ui";\n', FIELD_FUNCS + ["urlCredentialsProblem"], """
      fetch = async () => { throw new TypeError("Request cannot be constructed from a URL that includes credentials"); };
      let msg = null;
      try { await apiFetch("/vehicles"); } catch (e) { msg = e.message; }
      console.log(JSON.stringify(msg));
    """)
    assert out == CRED_TEXT, out


@needs_node
def test_a_failed_first_load_leaves_an_error_banner_that_the_context_sync_does_not_clear():
    stubs = SYNC_STUBS.replace("async function loadDrivers() {", "async function loadDrivers() { throw new Error('Spojenie so serverom zlyhalo.');") + """
const boot_banner = { classList: { _on: false, add() { this._on = true; }, remove() { this._on = false; } } };
const boot_banner_text = { textContent: "" };
"""
    out = run_node(stubs, CTX_FUNCS + ["showBootError", "clearBootError"], """
      await bootstrap();
      const afterBoot = { shown: boot_banner.classList._on, text: boot_banner_text.textContent };
      clearStatus && clearStatus();          // what a context change does to the status line
      console.log(JSON.stringify({ afterBoot, stillShown: boot_banner.classList._on }));
    """.replace("clearStatus && clearStatus();", "if (typeof clearStatus === 'function') clearStatus();"))
    assert out["afterBoot"] == {"shown": True, "text": "Údaje sa nepodarilo načítať. Spojenie so serverom zlyhalo."}, out
    assert out["stillShown"] is True


@needs_node
def test_a_successful_load_hides_the_banner_and_the_retry_button_runs_the_load_again():
    stubs = SYNC_STUBS + """
let fail = true;
const boot_banner = { classList: { _on: false, add() { this._on = true; }, remove() { this._on = false; } } };
const boot_banner_text = { textContent: "" };
"""
    stubs = stubs.replace("async function loadDrivers() {", "async function loadDrivers() { if (fail) throw new Error('Spojenie so serverom zlyhalo.');")
    out = run_node(stubs, CTX_FUNCS + ["showBootError", "clearBootError", "retryBoot"], """
      await bootstrap();
      const failed = boot_banner.classList._on;
      fail = false;
      await retryBoot();
      console.log(JSON.stringify({ failed, afterRetry: boot_banner.classList._on }));
    """)
    assert out == {"failed": True, "afterRetry": False}, out


@needs_node
def test_the_empty_context_box_does_not_claim_there_is_no_car_when_the_load_failed():
    out = run_node("function esc(v) { return String(v); }\nfunction bootstrap() {}\n", ["contextStateHtml"], """
      const normal = contextStateHtml("missing", false, false);
      bootstrap.failed = true;
      const failed = contextStateHtml("missing", false, false);
      console.log(JSON.stringify({ normal, failed }));
    """)
    assert "Zatiaľ nie je zadané žiadne auto" in out["normal"]
    assert "Zatiaľ nie je zadané žiadne auto" not in out["failed"] and "nepodarilo načítať" in out["failed"], out


# ---------------------------------------------------------------- Y8: layout rules (measured in headless Chromium by hand, see the report)

def _css():
    return re.search(r"<style>(.*?)</style>", HTML, re.S).group(1)


def test_layout_rules_for_the_narrow_widths():
    css = _css()
    assert re.search(r"\.stepper\s*\{[^}]*flex-wrap:\s*wrap", css)
    assert re.search(r"@media \(max-width: 1180px\) \{\s*\.rec \{ grid-template-columns: 28px minmax\(0, 1fr\) auto;", css)   # same breakpoint as .month-layout
    assert re.search(r"@media \(max-width: 1180px\) \{ \.month-layout \{ grid-template-columns: minmax\(0, 1fr\); \} \}", css)
    assert re.search(r"th\.txt, td\.txt \{[^}]*overflow-wrap:\s*break-word", css) and "overflow-wrap: anywhere; }" not in re.search(r"th\.txt, td\.txt \{[^}]*\}", css).group(0)
    assert re.search(r"\.fuel-est \{[^}]*flex-wrap:\s*nowrap", css)
    assert re.search(r"@media \(max-width: 700px\) \{[^@]*\.actions-col \{ position: static; box-shadow: none; \}", css)


# ---------------------------------------------------------------- Y11: the description of the full Excel export

def test_full_excel_export_description_says_it_is_the_whole_vehicle_year():
    # the file has 12 month sheets of the vehicle's year plus a sheet Tankovania (README of the backend stream, X1)
    assert re.search(r'downloadMonthPlanFullXlsx\(event\)">Plán s tankovaniami \(Excel\)</button><p class="muted">Celý rok vozidla: 12 hárkov mesiacov a hárok Tankovania\.</p>', HTML)
