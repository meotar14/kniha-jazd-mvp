"""0.6.6: errors at the field, labelled CSV import, selection count, default month, busy text of the trip save, focus after the guard.
Node-based (no browser), invented data."""
import json
import re

from ui_helpers import INDEX_HTML, needs_node, run_node
from test_ui_quickadd import EST_FUNCS, EST_STUBS, FILLED

HTML = INDEX_HTML.read_text(encoding="utf-8")

# ---- a tiny fake DOM: elements by id, a note inserted after an input, focus log ----
DOM_STUBS = """
const dom = {}; const focusLog = []; const out = { textContent: "" }; const announced = [];
class FakeEl {
  constructor(id) { this.id = id; this.attrs = {}; this.cls = new Set(); this.textContent = ""; this.value = ""; this.after = null; this.isConnected = true;
    this.classList = { add: c => this.cls.add(c), remove: c => this.cls.delete(c), contains: c => this.cls.has(c) }; }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; } removeAttribute(k) { delete this.attrs[k]; }
  insertAdjacentElement(pos, el) { if (pos !== "afterend") throw new Error(pos); this.after = el; dom[el.id] = el; el.remove = () => { this.after = null; delete dom[el.id]; }; return el; }
  focus() { focusLog.push(this.id); }
}
function addInputs(...ids) { for (const id of ids) dom[id] = new FakeEl(id); }
const document = { getElementById: id => dom[id] || null, createElement: () => new FakeEl(""), activeElement: null };
function announce(text, isError) { announced.push([text, Boolean(isError)]); }
let nextResponse = null;
async function fetch(path, cfg) { const r = nextResponse; return { ok: r.status < 400, status: r.status, text: async () => JSON.stringify(r.body) }; }
const marked = () => Object.keys(dom).filter(id => dom[id].cls && dom[id].cls.has("field-invalid"));
const notes = () => Object.keys(dom).filter(id => id.startsWith("fe_")).map(id => [id, dom[id].textContent]);
"""
# 0.8.0: callApi now sends every request through apiFetch and builds its error with apiFailure, so the test cuts both out too (no assertion changed).
FIELD_FUNCS = ["FIELD_INPUTS", "fieldState", "FIELD_LABELS_SK", "fieldLabelSk", "validationItemText", "validationDetailText", "readApiPayload", "apiErrorText",
               "apiFetch", "apiFailure", "callApi", "clearFieldMark", "clearFieldMarks", "markFieldError", "showFieldErrors", "onFieldEdited", "showError"]

DETAIL_TWO = [
    {"loc": ["body", "start_address"], "msg": "Hodnota musí mať aspoň 3 znaky.", "type": "string_too_short"},
    {"loc": ["body", "distance_km"], "msg": "Hodnota musí byť väčšia ako 0.", "type": "greater_than"},
]
SENTENCE_TWO = "Chyba 422: Štartová adresa: hodnota musí mať aspoň 3 znaky. Vzdialenosť (km): hodnota musí byť väčšia ako 0."


def _f(scenario):
    return run_node(DOM_STUBS, FIELD_FUNCS, scenario)


def _submit(form, detail, ids):
    """Run a failing POST through the real callApi and the real showError(e, form)."""
    return f"""
      addInputs({', '.join(json.dumps(i) for i in ids)});
      nextResponse = {{ status: 422, body: {{ detail: {json.dumps(detail)} }} }};
      try {{ await callApi("/x", "POST", {{}}); }} catch (e) {{ showError(e, {json.dumps(form)}); }}
    """


@needs_node
def test_422_with_two_errors_marks_two_inputs_with_a_message_under_each_and_focuses_the_first():
    out = _f(_submit("trip", DETAIL_TWO, ["t_start", "t_dist", "t_note"]) + """
      console.log(JSON.stringify({ marked: marked(), notes: notes(), focus: focusLog, banner: out.textContent,
        aria: dom.t_start.attrs, noteClass: dom["fe_t_start"].className, other: dom.t_note.attrs }));
    """)
    assert out["marked"] == ["t_start", "t_dist"]
    assert out["notes"] == [["fe_t_start", "Hodnota musí mať aspoň 3 znaky."], ["fe_t_dist", "Hodnota musí byť väčšia ako 0."]]
    assert out["focus"] == ["t_start"]
    assert out["aria"] == {"aria-invalid": "true", "aria-describedby": "fe_t_start"}
    assert out["noteClass"] == "field-error" and out["other"] == {}
    assert out["banner"] == SENTENCE_TWO   # the full sentence stays exactly as before


@needs_node
def test_typing_clears_only_that_input_and_the_next_submit_clears_everything_that_is_left():
    out = _f(_submit("trip", DETAIL_TWO, ["t_start", "t_dist"]) + """
      onFieldEdited({ target: dom.t_start });
      const afterTyping = { marked: marked(), notes: notes(), attrs: dom.t_start.attrs };
      onFieldEdited({ target: { id: "somewhere_else" } });   // an input that was never marked changes nothing
      nextResponse = { status: 200, body: { id: 1 } };
      await callApi("/x", "POST", {});                         // the next submit
      console.log(JSON.stringify({ afterTyping, afterSubmit: { marked: marked(), notes: notes(), attrs: dom.t_dist.attrs } }));
    """)
    assert out["afterTyping"] == {"marked": ["t_dist"], "notes": [["fe_t_dist", "Hodnota musí byť väčšia ako 0."]], "attrs": {}}
    assert out["afterSubmit"] == {"marked": [], "notes": [], "attrs": {}}


@needs_node
def test_a_prior_aria_describedby_is_kept_and_restored():
    out = _f("""
      addInputs("t_start"); dom.t_start.setAttribute("aria-describedby", "hint1");
    """ + _submit("trip", DETAIL_TWO[:1], []) + """
      const during = dom.t_start.attrs["aria-describedby"];
      clearFieldMarks();
      console.log(JSON.stringify({ during, after: dom.t_start.attrs }));
    """)
    assert out == {"during": "hint1 fe_t_start", "after": {"aria-describedby": "hint1"}}


@needs_node
def test_an_error_without_an_input_in_the_form_stays_banner_only_and_the_text_is_unchanged():
    detail = [{"loc": ["body", "company_name"], "msg": "Hodnota je príliš dlhá.", "type": "x"},
              {"loc": ["body", 0], "msg": "Neplatná hodnota.", "type": "x"},
              {"loc": ["query", "start_address"], "msg": "Nie.", "type": "x"},
              {"loc": ["body", "end_address"], "msg": "Hodnota musí mať aspoň 3 znaky.", "type": "x"}]
    out = _f(_submit("trip", detail, ["t_start"]) + """
      console.log(JSON.stringify({ marked: marked(), notes: notes(), focus: focusLog, banner: out.textContent, announced }));
    """)   # t_end does not exist in this fake form, company_name is not a field of the trip form
    assert out["marked"] == [] and out["notes"] == [] and out["focus"] == []
    assert out["banner"].startswith("Chyba 422: Názov spoločnosti: hodnota je príliš dlhá. Neplatná hodnota.")
    assert out["announced"] == [[out["banner"], True]]


@needs_node
def test_a_string_error_and_an_error_without_a_list_mark_nothing():
    out = _f("""
      addInputs("t_start");
      nextResponse = { status: 400, body: { detail: "Plán neexistuje." } };
      try { await callApi("/x", "POST", {}); } catch (e) { showError(e, "trip"); }
      showError("Chyba 500: x", "trip"); showError(new Error("Failed to fetch"), "trip"); showError("text", "noSuchForm");
      console.log(JSON.stringify({ marked: marked(), banner: out.textContent }));
    """)
    assert out == {"marked": [], "banner": "text"}


@needs_node
def test_the_edit_dialog_uses_its_own_ids_and_a_client_check_marks_its_input_too():
    detail = [{"loc": ["body", "trip_date"], "msg": "Zadaj platný dátum.", "type": "date"}, {"loc": ["body", "note"], "msg": "Poznámka je príliš dlhá.", "type": "x"}]
    out = _f(_submit("editTrip", detail, ["t_date", "edit_trip_date", "edit_trip_note"]) + """
      const first = { marked: marked(), focus: focusLog.slice() };
      clearFieldMarks();
      showError("Vyber dátum.", { field: "edit_trip_date" });
      console.log(JSON.stringify({ first, client: { marked: marked(), notes: notes(), banner: out.textContent, focus: focusLog, announced: announced.length } }));
    """)
    assert out["first"] == {"marked": ["edit_trip_date", "edit_trip_note"], "focus": ["edit_trip_date"]}   # t_date of the add form stays clean
    assert out["client"] == {"marked": ["edit_trip_date"], "notes": [["fe_edit_trip_date", "Vyber dátum."]], "banner": "Vyber dátum.",
                             "focus": ["edit_trip_date", "edit_trip_date"], "announced": 2}


@needs_node
def test_add_form_of_a_refuel_and_a_later_success_leave_no_mark_behind():
    detail = [{"loc": ["body", "liters"], "msg": "Hodnota musí byť väčšia ako 0.", "type": "x"}]
    out = _f(_submit("refuel", detail, ["r_liters"]) + """
      const failed = marked();
      nextResponse = { status: 200, body: { id: 5 } };
      const result = await callApi("/refuels", "POST", {});
      console.log(JSON.stringify({ failed, left: marked(), notes: notes(), attrs: dom.r_liters.attrs, result }));
    """)
    assert out["failed"] == ["r_liters"]
    assert out["left"] == [] and out["notes"] == [] and out["attrs"] == {} and out["result"] == {"id": 5}


@needs_node
def test_reading_does_not_clear_marks():
    out = _f(_submit("trip", DETAIL_TWO[:1], ["t_start"]) + """
      nextResponse = { status: 200, body: [] };
      await callApi("/trips");
      console.log(JSON.stringify(marked()));
    """)
    assert out == ["t_start"]


def test_field_table_ids_exist_in_the_page_and_every_form_passes_its_key():
    script = HTML
    from ui_helpers import extract_const, inline_script
    table = extract_const(inline_script(), "FIELD_INPUTS")
    assert table, "FIELD_INPUTS missing"
    forms = re.findall(r"^\s{8}(\w+): \{(.*?)\},?$", table, re.M)
    keys = [k for k, _ in forms]
    assert set(keys) == {"vehicle", "editVehicle", "driver", "editDriver", "customer", "editCustomer", "plan", "editPlan", "holiday",
                         "trip", "editTrip", "refuel", "editRefuel"}
    for key, body in forms:
        for field, input_id in re.findall(r'(\w+): "(\w+)"', body):
            assert f'id="{input_id}"' in script, (key, input_id)
        assert f'showError(e, "{key}")' in script, key
    for text, field in [("Vyber dátum.", "holiday_date"), ("Vyber dátum jazdy.", "t_date"), ("Vyber dátum tankovania.", "r_date"),
                        ("Vyber dátum.", "edit_trip_date"), ("Vyber dátum tankovania.", "edit_refuel_date")]:
        assert f'showError("{text}", {{ field: "{field}" }})' in script or f'showError("{text}", {{ field: "{field}" }})'.replace('"', "'") in script, (text, field)


def test_the_marks_have_a_style_in_both_themes_and_listen_to_typing():
    assert re.search(r"\.field-invalid\s*\{[^}]*var\(--danger\)", HTML)
    assert re.search(r"\.field-error\s*\{[^}]*var\(--danger\)", HTML)
    assert 'document.addEventListener("input", onFieldEdited)' in HTML and 'document.addEventListener("change", onFieldEdited)' in HTML


# ---- P2 labelled import ----

def test_every_import_select_has_a_label_and_a_first_option():
    for sel, text in [("import_name_col", "Stĺpec s názvom zákazníka"), ("import_addr_col", "Stĺpec s adresou"),
                      ("import_dist_col", "Stĺpec so vzdialenosťou od základne (nepovinné)")]:
        assert re.search(rf'<label for="{sel}">{re.escape(text)}</label>', HTML), sel
        select = re.search(rf'<select id="{sel}">(.*?)</select>', HTML, re.S)
        assert select and re.search(r"<option value=\"\">[^<]+</option>", select.group(1)), sel
    assert re.search(r'<label for="import_customers_file">[^<]+</label>', HTML)
    # the three selects keep their ids and the file input keeps its id
    for i in ("import_customers_file", "import_name_col", "import_addr_col", "import_dist_col"):
        assert f'id="{i}"' in HTML


@needs_node
def test_import_without_a_file_says_so_in_the_block_and_keeps_the_banner():
    out = run_node(DOM_STUBS + """
      addInputs("import_customers_file"); dom.import_customers_file.files = [];
    """, ["FIELD_INPUTS", "fieldState", "clearFieldMark", "clearFieldMarks", "markFieldError", "showFieldErrors", "showError", "importCustomersCsv"], """
      document.getElementById = id => dom[id] || null;
      await importCustomersCsv();
      console.log(JSON.stringify({ banner: out.textContent, marked: marked(), notes: notes() }));
    """)
    assert out == {"banner": "Vyber CSV súbor.", "marked": ["import_customers_file"], "notes": [["fe_import_customers_file", "Vyber CSV súbor."]]}


# ---- P3 selection count ----

SEL_STUBS = DOM_STUBS + """
const selectedIds = { vehicles: new Set(), drivers: new Set(), customers: new Set(), plans: new Set(), trips: new Set(), refuels: new Set() };
const lastSelectedRowIndex = { vehicles: null, drivers: null, customers: null, plans: null, trips: null, refuels: null };
const tableIdByEntity = { trips: "trips_table", refuels: "refuels_table", customers: "customers_table" };
for (const k of Object.keys(selectedIds)) addInputs("sel_count_" + k);
function counts() { const o = {}; for (const k of Object.keys(selectedIds)) o[k] = dom["sel_count_" + k].textContent; return o; }
function table(entity, ids) {
  const boxes = ids.map((id, i) => ({ checked: false, getAttribute: a => (a === "data-id" ? String(id) : null) }));
  dom[tableIdByEntity[entity]] = { querySelectorAll: () => boxes, boxes };
  return boxes;
}
"""
SEL_FUNCS = ["updateSelectionCount", "toggleSelection", "pruneSelectionToRows", "clearSelection", "clearRefuelsView"]


@needs_node
def test_count_follows_select_unselect_range_and_prune():
    out = run_node(SEL_STUBS + "let refuelsCache = []; function render() {}", SEL_FUNCS, """
      const boxes = table("trips", [10, 11, 12, 13, 14]);
      const log = [];
      toggleSelection("trips", 10, true, 0, { shiftKey: false }); log.push(counts().trips);
      toggleSelection("trips", 12, true, 2, { shiftKey: false }); log.push(counts().trips);
      toggleSelection("trips", 12, false, 2, { shiftKey: false }); log.push(counts().trips);
      toggleSelection("trips", 14, true, 4, { shiftKey: true }); log.push(counts().trips);        // range from the last click (index 2) to 4: 10, 12, 13, 14
      toggleSelection("trips", 10, true, 0, { shiftKey: true }); log.push(counts().trips);        // range 0..4 -> all five
      const removed = pruneSelectionToRows("trips", [{ id: 10 }, { id: 11 }]); log.push(counts().trips);
      toggleSelection("customers", 1, true, 0, null); log.push(counts().customers, counts().trips);
      clearSelection("customers"); log.push(counts().customers);
      selectedIds.refuels.add(5); updateSelectionCount("refuels"); const r1 = counts().refuels;
      clearRefuelsView();
      console.log(JSON.stringify({ log, removed, r1, r2: counts().refuels, size: selectedIds.trips.size }));
    """)
    assert out["log"] == ["Vybrané: 1", "Vybrané: 2", "Vybrané: 1", "Vybrané: 4", "Vybrané: 5", "Vybrané: 2", "Vybrané: 1", "Vybrané: 2", "Vybrané: 0"]
    assert out["removed"] == 3 and out["size"] == 2
    assert out["r1"] == "Vybrané: 1" and out["r2"] == "Vybrané: 0"


@needs_node
def test_count_text_is_only_touched_when_it_changes():
    out = run_node(SEL_STUBS, ["updateSelectionCount"], """
      let writes = 0; const el = dom.sel_count_trips; let text = "Vybrané: 0";
      Object.defineProperty(el, "textContent", { get: () => text, set: v => { writes += 1; text = v; } });
      updateSelectionCount("trips"); updateSelectionCount("trips"); selectedIds.trips.add(1); updateSelectionCount("trips"); updateSelectionCount("trips");
      updateSelectionCount("nonexistent");   // an unknown entity or a missing element never throws
      console.log(JSON.stringify({ writes, text }));
    """)
    assert out == {"writes": 1, "text": "Vybrané: 1"}


def test_every_table_with_selection_has_a_live_count():
    # vehicles, drivers, customers: plain count right after their bulk button (not in a grid)
    for entity, button in [("vehicles", "bulkDeleteVehicles"), ("drivers", "bulkDeleteDrivers"), ("customers", "bulkSetCustomersGeneration(false)")]:
        assert re.search(rf'<span class="sel-count" id="sel_count_{entity}" aria-live="polite">Vybrané: 0</span>', HTML), entity
    # plans, trips, refuels: outside the toolbar grid, trips and refuels say what they count
    assert re.search(r'<span class="sel-count" id="sel_count_plans" aria-live="polite">Vybrané: 0</span>', HTML)
    assert re.search(r'<span class="sel-count" id="sel_count_trips" data-label="Vybrané jazdy" aria-live="polite">Vybrané jazdy: 0</span>', HTML)
    assert re.search(r'<span class="sel-count" id="sel_count_refuels" data-label="Vybrané tankovania" aria-live="polite">Vybrané tankovania: 0</span>', HTML)
    assert re.search(r"\.sel-count\s*\{[^}]*var\(--muted\)", HTML)
    # the bulk deletes clear through the one function
    assert not re.search(r"selectedIds\.\w+\.clear\(\)", re.sub(r"function clearSelection.*?\n      }\n", "", HTML, flags=re.S).replace("clearRefuelsView", ""))


# ---- P4 default month ----

MONTH_STUBS = """
let FAKE_MONTH = 6;
const RealDate = Date;
globalThis.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(2031, FAKE_MONTH - 1, 15); } };
const holiday_year = { value: "" }, m_year = { value: "" };
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let monthPlanStartTouched = true, monthPlanBaseTouched = true;
const m_vid = { value: "" }, m_month = { value: "" }, m_start = { value: "" }, m_base = { value: "" }, m_end = { value: "" };
function handleMonthPlanVehicleChange() {}
function openModalById() {}
"""


@needs_node
def test_new_plan_month_comes_from_the_clock_for_two_months_and_the_header_context_wins():
    for month in (6, 11):
        out = run_node(MONTH_STUBS, ["defaultYear", "defaultMonth", "startNewPlanFromContext"], f"""
          FAKE_MONTH = {month};
          startNewPlanFromContext(); const a = m_month.value;
          m_month.value = "9"; startNewPlanFromContext(); const b = m_month.value;
          guideCtx.month = 2; startNewPlanFromContext();
          console.log(JSON.stringify({{ a, b, c: m_month.value }}));
        """)
        assert out == {"a": str(month), "b": str(month), "c": "2"}


def test_markup_has_no_fixed_default_month():
    assert not re.search(r'id="m_month"[^>]*value="', HTML)


# ---- P5 busy text of the trip save ----

@needs_node
def test_trip_save_shows_the_busy_text_while_it_runs_and_gets_its_label_back_also_after_a_failure():
    out = run_node(EST_STUBS + "\nconst document = { activeElement: null };", EST_FUNCS, "t_save.textContent = 'Uložiť jazdu';" + FILLED + """
      let during = null; let fail = false;
      const base = callApi;
      callApi = async (path, method, body) => { if (method === "POST") { during = [t_save.disabled, t_save.textContent]; if (fail) throw new Error("Chyba 422: x"); } return base(path, method, body); };
      await createTrip(); const ok = t_save.textContent;
      fail = true; await createTrip();
      console.log(JSON.stringify({ during, ok, failed: [t_save.disabled, t_save.textContent] }));
    """)
    assert out == {"during": [True, "Ukladám…"], "ok": "Uložiť jazdu", "failed": [False, "Uložiť jazdu"]}


# ---- P6 focus after the guard ----

GUARD_STUBS = """
const document = { activeElement: null };
function mkBtn() { const b = { disabled: false, textContent: "Uložiť", isConnected: true, focused: 0, focus() { this.focused += 1; document.activeElement = this; } }; return b; }
"""


@needs_node
def test_focus_returns_to_the_button_only_when_it_had_the_focus():
    out = run_node(GUARD_STUBS, ["focusSnapshot", "giveFocusBack", "runGuarded"], """
      const a = mkBtn(), b = mkBtn(), c = mkBtn(), d = mkBtn();
      document.activeElement = a;
      await runGuarded("a", a, a, "Ukladám…", async () => { document.activeElement = null; });   // a disabled button loses the focus in a browser
      document.activeElement = null;
      await runGuarded("b", b, b, "Ukladám…", async () => {});                                     // had no focus
      document.activeElement = c; c.isConnected = false;                                           // detached
      await runGuarded("c", c, c, "Ukladám…", async () => {});
      document.activeElement = d;
      await runGuarded("d", d, d, "Ukladám…", async () => { throw new Error("x"); }).catch(() => {});   // also after a failure
      await runGuarded("e", null, null, "Ukladám…", async () => {});                               // no button at all
      const bad = { disabled: false, textContent: "x", isConnected: true, focus() { throw new Error("hidden"); } };
      document.activeElement = bad; await runGuarded("f", bad, bad, "…", async () => {});
      console.log(JSON.stringify({ a: [a.focused, a.disabled, a.textContent], b: b.focused, c: c.focused, d: d.focused }));
    """)
    assert out == {"a": [1, False, "Uložiť"], "b": 0, "c": 0, "d": 1}


@needs_node
def test_without_a_document_the_guard_still_works():
    out = run_node("", ["focusSnapshot", "giveFocusBack", "runGuarded"], """
      const b = { disabled: false, textContent: "U" };
      await runGuarded("k", b, b, "…", async () => {});
      console.log(JSON.stringify([b.disabled, b.textContent]));
    """)
    assert out == [False, "U"]


@needs_node
def test_trip_save_gives_the_focus_back_too():
    out = run_node(EST_STUBS + """
const document = { activeElement: null };
t_save.isConnected = true; t_save.focused = 0; t_save.focus = function () { this.focused += 1; };
""", EST_FUNCS + ["focusSnapshot", "giveFocusBack"], "document.activeElement = t_save;" + FILLED + """
      await createTrip();
      document.activeElement = null; await createTrip();
      console.log(JSON.stringify(t_save.focused));
    """)
    assert out == 1


# ---- C1: marks do not survive leaving the form ----

LEAVE_STUBS = DOM_STUBS + """
let activeModalId = null, modalOpener = null, modalSubmitHandler = null, modalDeleteHandler = null;
function restoreFocusAfterDialog() {}
function modalFocusable() { return []; }
function clearStatus() {}
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let monthPlanStartTouched = true, monthPlanBaseTouched = true;
const m_vid = { value: "" }, m_year = new FakeEl("m_year"), m_month = new FakeEl("m_month"), m_start = { value: "" }, m_base = { value: "" }, m_end = { value: "" };
dom.m_year = m_year; dom.m_month = m_month; dom.modal_plan = new FakeEl("modal_plan");
function handleMonthPlanVehicleChange() {}
"""
LEAVE_FUNCS = ["defaultYear", "defaultMonth", "openModalById", "closeModalById", "closeFormModal", "openTab", "startNewPlanFromContext"]
PLAN_422 = [{"loc": ["body", "year"], "msg": "Hodnota musí byť aspoň 2020.", "type": "x"}]


@needs_node
def test_a_mark_on_the_plan_dialog_is_gone_after_close_and_reopen_with_the_original_describedby():
    out = run_node(LEAVE_STUBS, FIELD_FUNCS + LEAVE_FUNCS, """
      m_year.setAttribute("aria-describedby", "hint1");
      nextResponse = { status: 422, body: { detail: %s } };
      try { await callApi("/month-plans", "POST", {}); } catch (e) { showError(e, "plan"); }
      const during = marked();
      closeModalById("modal_plan");
      startNewPlanFromContext();
      console.log(JSON.stringify({ during, marked: marked(), notes: notes(), attrs: m_year.attrs, marks: fieldState.marks.length }));
    """ % json.dumps(PLAN_422))
    assert out["during"] == ["m_year"]
    assert out["marked"] == [] and out["notes"] == [] and out["marks"] == 0
    assert out["attrs"] == {"aria-describedby": "hint1"}


@needs_node
def test_a_mark_inside_an_edit_dialog_is_gone_after_closeFormModal():
    out = run_node(LEAVE_STUBS + """
const editModal = new FakeEl("edit_modal"), editModalBody = { innerHTML: "x" }, editModal_msg = new FakeEl("edit_modal_msg");
""", FIELD_FUNCS + LEAVE_FUNCS, """
      addInputs("edit_trip_date");
      nextResponse = { status: 422, body: { detail: [{ loc: ["body", "trip_date"], msg: "Zadaj platný dátum.", type: "x" }] } };
      try { await callApi("/trips/1", "PUT", {}); } catch (e) { showError(e, "editTrip"); }
      const during = marked();
      closeFormModal();
      console.log(JSON.stringify({ during, marked: marked(), notes: notes(), marks: fieldState.marks.length, attrs: dom.edit_trip_date.attrs }));
    """)
    assert out == {"during": ["edit_trip_date"], "marked": [], "notes": [], "marks": 0, "attrs": {}}


@needs_node
def test_openTab_clears_a_mark_on_a_static_form():
    out = run_node(LEAVE_STUBS + """
document.querySelectorAll = () => []; document.querySelector = () => ({ classList: { add() {}, remove() {} }, setAttribute() {} });
dom["tab-jazdy"] = { classList: { add() {}, remove() {} } };
""", FIELD_FUNCS + LEAVE_FUNCS, """
      addInputs("c_name");
      nextResponse = { status: 422, body: { detail: [{ loc: ["body", "name"], msg: "Hodnota je povinná.", type: "x" }] } };
      try { await callApi("/customers", "POST", {}); } catch (e) { showError(e, "customer"); }
      const during = marked();
      openTab("jazdy");
      console.log(JSON.stringify({ during, marked: marked(), notes: notes(), marks: fieldState.marks.length }));
    """)
    assert out == {"during": ["c_name"], "marked": [], "notes": [], "marks": 0}

# ---- D1: the focus restore never overrides a focus that is somewhere else ----

FOCUS_LOG_STUBS = DOM_STUBS + """
FakeEl.prototype.focus = function () { focusLog.push(this.id); document.activeElement = this; };
document.body = { isBody: true }; document.documentElement = { isRoot: true };
function mkBtn(id) { const b = new FakeEl(id); b.disabled = false; b.textContent = "Uložiť"; return b; }
"""
FOCUS_FUNCS = ["focusSnapshot", "giveFocusBack", "runGuarded"]


@needs_node
def test_a_guarded_save_with_a_422_leaves_the_focus_on_the_marked_input():
    out = run_node(FOCUS_LOG_STUBS, FIELD_FUNCS + FOCUS_FUNCS, """
      addInputs("c_name"); const btn = mkBtn("c_save");
      document.activeElement = btn;
      await runGuarded("k", btn, btn, "Ukladám…", async () => {
        document.activeElement = null;   // the browser drops the focus of a disabled button
        nextResponse = { status: 422, body: { detail: [{ loc: ["body", "name"], msg: "Hodnota je povinná.", type: "x" }] } };
        try { await callApi("/customers", "POST", {}); } catch (e) { showError(e, "customer"); }
      });
      console.log(JSON.stringify({ active: document.activeElement && document.activeElement.id, focusLog }));
    """)
    assert out == {"active": "c_name", "focusLog": ["c_name"]}


@needs_node
def test_trip_save_with_a_422_leaves_the_focus_on_the_marked_input():
    out = run_node(EST_STUBS + """
const document = { activeElement: null, body: { isBody: true } };
t_save.isConnected = true; t_save.focused = 0; t_save.focus = function () { this.focused += 1; document.activeElement = this; };
const t_start_el = { id: "t_start" };
""", EST_FUNCS + FOCUS_FUNCS[:2], "document.activeElement = t_save;" + FILLED + """
      callApi = async () => { document.activeElement = null; throw new Error("Chyba 422: x"); };
      showError = () => { document.activeElement = t_start_el; };   // what showError(e, "trip") does: focus the first marked input
      await createTrip();
      console.log(JSON.stringify({ active: document.activeElement.id, restored: t_save.focused }));
    """)
    assert out == {"active": "t_start", "restored": 0}


@needs_node
def test_focus_moved_to_another_input_meanwhile_stays_and_focus_lost_to_body_returns():
    out = run_node(FOCUS_LOG_STUBS, FIELD_FUNCS + FOCUS_FUNCS, """
      const other = new FakeEl("other"); const a = mkBtn("a"), b = mkBtn("b"), c = mkBtn("c"), d = mkBtn("d");
      document.activeElement = a;
      await runGuarded("a", a, a, "…", async () => { document.activeElement = other; });
      const keptOther = document.activeElement.id;
      document.activeElement = b;
      await runGuarded("b", b, b, "…", async () => { document.activeElement = document.body; });
      const afterBody = document.activeElement.id;
      document.activeElement = c;
      await runGuarded("c", c, c, "…", async () => { document.activeElement = document.documentElement; });
      const afterRoot = document.activeElement.id;
      document.activeElement = d;
      await runGuarded("d", d, d, "…", async () => {});   // still on the button itself
      console.log(JSON.stringify({ keptOther, afterBody, afterRoot, d: document.activeElement.id }));
    """)
    assert out == {"keptOther": "other", "afterBody": "b", "afterRoot": "c", "d": "d"}


@needs_node
def test_a_detached_button_never_throws_and_gets_no_focus():
    out = run_node(FOCUS_LOG_STUBS, FIELD_FUNCS + FOCUS_FUNCS, """
      const a = mkBtn("a"); document.activeElement = a;
      await runGuarded("a", a, a, "…", async () => { document.activeElement = null; a.isConnected = false; });
      console.log(JSON.stringify({ active: document.activeElement, focusLog }));
    """)
    assert out == {"active": None, "focusLog": []}



# ---- D5 (replaces D2): the counts of the toolbar grids are outside the grid, the original buttons are direct children ----

def _toolbar_blocks():
    return re.findall(r'<div class="toolbar"[^>]*>(.*?)\n\s*</div>', HTML, re.S)


def test_counts_of_the_grids_are_outside_every_toolbar_and_the_buttons_are_direct_children_again():
    assert "bulk-pair" not in HTML
    for entity in ("plans", "trips", "refuels"):
        for block in _toolbar_blocks():
            assert f"sel_count_{entity}" not in block, entity
    plans = re.search(r'<div class="toolbar">(?:(?!</div>).)*?<button onclick="bulkDeletePlans\(\)">Zmazať vybrané</button>\s*<button onclick="safely\(loadMonthPlans\)">Filtrovať</button>\s*</div>\s*'
                      r'<p class="sel-count-line"><span class="sel-count" id="sel_count_plans" aria-live="polite">Vybrané: 0</span></p>\s*<div class="table-wrap"><table id="plans_table">', HTML, re.S)
    assert plans
    bulk = re.search(r'<div class="toolbar">\s*<button onclick="bulkDeleteTrips\(\)">Zmazať vybrané jazdy</button>\s*<select id="list_mid_refuels"></select>\s*'
                     r'<button onclick="bulkDeleteRefuels\(\)">Zmazať vybrané tankovania</button>\s*<button onclick="safely\(loadRefuelsByMonth\)">Načítať tankovania pre plán</button>\s*</div>\s*</details>\s*'
                     r'<p class="sel-count-line">.*?sel_count_trips.*?sel_count_refuels.*?</p>', HTML, re.S)
    # 0.8.0 FIXES-PAGE (Y10): the loader buttons call safely(loadX) now (a failing load shows its message); same buttons, same places.
    # 0.8.0 FIXES-PAGE (Y5): the two counters moved out of the collapsed "Hromadné akcie" block (the tester saw no count while it was closed);
    # they are still outside every toolbar and still follow the buttons of the block, now on one line right under it.
    assert bulk
    assert re.search(r"\.sel-count-line\s*\{\s*margin:\s*4px 0 0;\s*\}", HTML)


@needs_node
def test_count_text_carries_the_data_label_and_still_writes_only_on_change():
    out = run_node(SEL_STUBS, ["updateSelectionCount"], """
      dom.sel_count_trips.setAttribute("data-label", "Vybrané jazdy");
      let writes = 0; const el = dom.sel_count_trips; let text = "Vybrané jazdy: 0";
      Object.defineProperty(el, "textContent", { get: () => text, set: v => { writes += 1; text = v; } });
      updateSelectionCount("trips"); selectedIds.trips.add(1); selectedIds.trips.add(2); updateSelectionCount("trips"); updateSelectionCount("trips");
      dom.sel_count_refuels.setAttribute("data-label", "Vybrané tankovania"); selectedIds.refuels.add(9); updateSelectionCount("refuels");
      console.log(JSON.stringify({ writes, text, refuels: dom.sel_count_refuels.textContent, plain: (updateSelectionCount("customers"), dom.sel_count_customers.textContent) }));
    """)
    assert out == {"writes": 1, "text": "Vybrané jazdy: 2", "refuels": "Vybrané tankovania: 1", "plain": "Vybrané: 0"}


# ---- D3: CSV header names ----

CSV_FUNCS = ["escapeAttr", "esc", "csvHeaderOptions", "fillImportColumns", "importFileChanged"]
CSV_STUBS = """
const mk = () => ({ innerHTML: "" });
const import_name_col = mk(), import_addr_col = mk(), import_dist_col = mk();
const selects = () => [import_name_col.innerHTML, import_addr_col.innerHTML, import_dist_col.innerHTML];
const fileEvent = text => ({ target: { files: text === null ? [] : [{ text: async () => text }] } });
"""
PLACEHOLDER = "<option value=''>– najprv vyber CSV súbor –</option>"


@needs_node
def test_a_header_with_spaces_keeps_its_exact_value_and_shows_the_trimmed_text():
    out = run_node(CSV_STUBS, CSV_FUNCS, """
      await importFileChanged(fileEvent(' Meno ;Adresa ; Km\\nx;y;1'));
      console.log(JSON.stringify(selects()));
    """)
    assert out[0] == out[1] == out[2]
    assert '<option value=" Meno ">Meno</option>' in out[0]
    assert '<option value="Adresa ">Adresa</option>' in out[0] and '<option value=" Km">Km</option>' in out[0]
    assert out[0].startswith("<option value=''>– automatická detekcia –</option>")


@needs_node
def test_clearing_the_file_or_a_headerless_file_restores_the_placeholder_in_all_three_selects():
    out = run_node(CSV_STUBS, CSV_FUNCS, """
      await importFileChanged(fileEvent("a;b\\n1;2"));
      const loaded = selects();
      await importFileChanged(fileEvent(null)); const cleared = selects();
      await importFileChanged(fileEvent("a;b\\n1;2")); await importFileChanged(fileEvent("\\n1;2")); const headerless = selects();
      console.log(JSON.stringify({ loaded, cleared, headerless }));
    """)
    assert all("automatická detekcia" in x for x in out["loaded"])
    assert out["cleared"] == [PLACEHOLDER] * 3 and out["headerless"] == [PLACEHOLDER] * 3
    assert HTML.count(PLACEHOLDER.replace("'", '"')) == 3   # the markup shows the same text before any file



# ---- D4: a helper that cannot be found fails loudly ----

def test_a_missing_helper_fails_with_a_clear_message():
    import ui_helpers
    source = ui_helpers.run_node.__code__.co_consts
    assert any(isinstance(c, str) and "not found in the page" in c for c in source)
