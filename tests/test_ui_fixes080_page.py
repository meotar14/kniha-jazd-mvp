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
    assert "jazdy a tankovania" in label.lower() and "zlúč" in label.lower(), label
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
    assert out == {"line": "Zmazané: 2."}, out
