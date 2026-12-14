"""0.6.5: named delete questions, double-click guards with a busy label, default year from the clock. Node-based, invented data."""
import re

from ui_helpers import INDEX_HTML, needs_node, run_node

NB = " "

FMT_FUNCS = ["formatNumberSk", "formatDateShort"]

DELETE_STUBS = """
let tripsCache = [{ id: 812, trip_date: "2026-03-05", start_address: "Base Street 1", end_address: "Far Place 5", distance_km: 1240.5, customer_name: "Alpha", note: "n" }];
let refuelsCache = [{ id: 7, refuel_date: "2026-03-09", liters: 40.25, total_price_eur: 61.5 }, { id: 8, refuel_date: "2026-03-10", liters: 30, total_price_eur: null }];
let asked = [], answer = false, calls = [];
function confirm(m) { asked.push(m); return answer; }
async function callApi(p, m) { calls.push(m + " " + p); return {}; }
function show() {} function showError(e) { asked.push("ERR " + e); }
async function loadTripsFiltered() {} async function loadRefuelsByMonth() {}
"""
DELETE_FUNCS = FMT_FUNCS + ["formatFixedSk", "deleteTripQuestion", "deleteRefuelQuestion", "deleteTrip", "deleteRefuel"]


def _del(scenario):
    return run_node(DELETE_STUBS, DELETE_FUNCS, scenario)


@needs_node
def test_delete_trip_names_date_route_and_km_not_the_number():
    out = _del("await deleteTrip(812); console.log(JSON.stringify({ m: asked[0], calls }));")
    assert out["m"] == f"Zmazať jazdu 5. 3. 2026, Base Street 1 – Far Place 5, 1{NB}240,5{NB}km?"
    assert "#" not in out["m"] and out["calls"] == []   # answered "no": nothing was sent


@needs_node
def test_delete_trip_route_is_cut_and_falls_back_to_customer_then_note():
    out = _del("""
      tripsCache = [
        { id: 1, trip_date: "2026-03-05", start_address: "A".repeat(80), end_address: "B", distance_km: 5 },
        { id: 2, trip_date: "2026-03-05", start_address: "", end_address: "", customer_name: "Alpha", distance_km: 5 },
        { id: 3, trip_date: "2026-03-05", start_address: "", end_address: "", note: "Servis", distance_km: 5 }];
      console.log(JSON.stringify([deleteTripQuestion(1), deleteTripQuestion(2), deleteTripQuestion(3)]));
    """)
    assert len(out[0]) < 100 and "…" in out[0] and out[0].endswith(f"5{NB}km?")
    assert out[1] == f"Zmazať jazdu 5. 3. 2026, Alpha, 5{NB}km?"
    assert out[2] == f"Zmazať jazdu 5. 3. 2026, Servis, 5{NB}km?"


@needs_node
def test_delete_refuel_names_date_litres_and_price_or_no_price():
    out = _del("""
      await deleteRefuel(7); await deleteRefuel(8);
      console.log(JSON.stringify(asked));
    """)
    assert out[0] == f"Zmazať tankovanie 9. 3. 2026, 40,3{NB}l, 61,50{NB}€?"
    assert out[1] == f"Zmazať tankovanie 10. 3. 2026, 30,0{NB}l, bez ceny?"


@needs_node
def test_delete_question_falls_back_to_the_number_when_the_record_is_gone():
    out = _del("""
      tripsCache = []; refuelsCache = [];
      const r = [await deleteTrip(999), await deleteRefuel(999)];
      console.log(JSON.stringify({ asked, r }));
    """)
    assert out["asked"] == ["Zmazať jazdu #999?", "Zmazať tankovanie #999?"]


@needs_node
def test_a_row_passed_in_wins_over_an_older_copy_in_the_cache_and_the_cache_serves_the_direct_button():
    out = _del("""
      const fresh = { id: 812, trip_date: "2026-04-01", start_address: "Nová", end_address: "Cesta", distance_km: 7 };
      const freshRefuel = { id: 7, refuel_date: "2026-04-02", liters: 10, total_price_eur: 20 };
      await deleteTrip(812, fresh); await deleteRefuel(7, freshRefuel);   // the dialog passes its own row
      await deleteTrip(812); await deleteRefuel(7);                        // the direct buttons use the lists
      console.log(JSON.stringify(asked));
    """)
    assert out[0] == f"Zmazať jazdu 1. 4. 2026, Nová – Cesta, 7{NB}km?"
    assert out[1] == f"Zmazať tankovanie 2. 4. 2026, 10,0{NB}l, 20,00{NB}€?"
    assert out[2].startswith("Zmazať jazdu 5. 3. 2026") and out[3].startswith("Zmazať tankovanie 9. 3. 2026")


def test_km_text_equals_the_month_list_formatter():
    out = run_node("", ["formatNumberSk", "formatKmSk"], """
      console.log(JSON.stringify([1240.5, 5, 0.25, 0, 12.34].map(v => [formatKmSk(v), `${formatNumberSk(v, 1)}\u00a0km`])));
    """)
    assert all(a.replace(NB, " ") == b.replace(NB, " ") for a, b in out), out


@needs_node
def test_confirmed_delete_still_sends_the_request():
    out = _del("answer = true; await deleteTrip(812); console.log(JSON.stringify({ calls }));")
    assert out["calls"] == ["DELETE /trips/812"]


def test_the_number_of_confirm_calls_is_unchanged():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert html.count("confirm(") == 14


# ---- double-click guards ----

GUARD_STUBS = """
let calls = [], release = null, failNext = false, notices = [];
const gate = () => new Promise(r => { release = r; });
let gated = null;
async function callApi(path, method, body) {
  calls.push({ path, method });
  if (gated) await gated;
  if (failNext) { failNext = false; throw new Error("Chyba 500"); }
  return { id: 1, month_plan_id: 0, one_way_km: 12.3, generated_trips: 2 };
}
function mkEl(v = "", text = "") { return { value: v, textContent: text, disabled: false, checked: false }; }
const c_name = mkEl("Alpha"), c_addr = mkEl("Street 1"), c_dist = mkEl("5"), c_active_gen = mkEl(), customer_catalog_vehicle = mkEl("");
const c_save = mkEl("", "Uložiť zákazníka"), c_calc = mkEl("", "Dopočítať km z mapy");
const r_vehicle = mkEl("1"), r_date = mkEl("2026-03-09"), r_liters = mkEl("40"), r_price = mkEl("60"), r_city = mkEl("X"), r_foreign = mkEl(), r_odo = mkEl(""), r_save = mkEl("", "Uložiť tankovanie");
const list_mid_refuels = mkEl(""), x_mid = mkEl("1"), x_private_km = mkEl(), generate_btn = mkEl(), generate_label = mkEl("", "Generovať jazdy"), generate_msg = mkEl();
const settingsCache = { company_base_address: "Base 1" }, s_company_base = mkEl("");
let plansCache = [], allPlansCache = [{ id: 1 }];
function show() {} function showError(e) { notices.push("ERR " + (e.message || e)); } function flashSaved() {}
async function loadCustomers() {} async function loadRefuelsByMonth() {} async function loadTripsFiltered() {} async function loadMonthPlans() {}
function closeModalById() {}
"""
GUARD_FUNCS = FMT_FUNCS + ["runGuarded", "createCustomer", "createRefuel", "generateMonth", "estimateCustomerDistance"]


def _g(scenario):
    return run_node(GUARD_STUBS, GUARD_FUNCS, scenario)


CASES = [
    ("createCustomer()", "c_save", "Uložiť zákazníka", "Ukladám…", "POST"),
    ("createRefuel()", "r_save", "Uložiť tankovanie", "Ukladám…", "POST"),
    ("generateMonth()", "generate_label", "Generovať jazdy", "Generujem…", "POST"),
    ("estimateCustomerDistance()", "c_calc", "Dopočítať km z mapy", "Počítam…", "GET"),
]


@needs_node
def test_a_second_call_while_the_first_runs_sends_one_request_and_shows_the_busy_label():
    for call, el, label, busy, _ in CASES:
        out = _g(f"""
          gated = gate();
          const first = {call};
          const seen = {el}.textContent, dis = {"generate_btn" if el == "generate_label" else el}.disabled;
          await {call};                 // double click
          release(); await first;
          console.log(JSON.stringify({{ n: calls.length, seen, dis, after: {el}.textContent }}));
        """)
        assert out["n"] == 1, call
        assert out["seen"] == busy and out["dis"] is True, call
        assert out["after"] == label, call


@needs_node
def test_the_label_is_restored_and_the_button_enabled_after_an_error():
    for call, el, label, busy, _ in CASES:
        out = _g(f"""
          failNext = true;
          await {call};
          const btn = {"generate_btn" if el == "generate_label" else el};
          console.log(JSON.stringify({{ after: {el}.textContent, disabled: btn.disabled, notices }}));
          await {call};                 // a new click works again
          console.log(JSON.stringify({{ after: {el}.textContent, disabled: btn.disabled, n: calls.length }}));
        """)
        assert out["after"] == label and out["disabled"] is False and out["n"] == 2, call


def test_generate_month_markup_unchanged_and_buttons_have_ids():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert html.count('onclick="generateMonth()"') == 1
    assert 'id="c_save"' in html and 'id="c_calc"' in html and 'id="r_save"' in html


# ---- default year ----

YEAR_STUBS = """
let FAKE_YEAR = 2031;
const RealDate = Date;
globalThis.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(FAKE_YEAR, 5, 15); } };
const holiday_year = { value: "" }, m_year = { value: "" };
const guideCtx = { vehicleId: null, year: null, month: null, planId: null };
let monthPlanStartTouched = true, monthPlanBaseTouched = true;
const m_vid = { value: "" }, m_month = { value: "3" }, m_start = { value: "" }, m_base = { value: "" }, m_end = { value: "" };
function handleMonthPlanVehicleChange() {}
function openModalById() {}
"""


@needs_node
def test_default_year_comes_from_the_clock_for_two_different_years():
    for year in (2031, 2044):
        out = run_node(YEAR_STUBS, ["defaultYear", "applyDefaultYears", "startNewPlanFromContext"], f"""
          FAKE_YEAR = {year};
          applyDefaultYears();
          const a = [holiday_year.value, m_year.value];
          m_year.value = "1999"; startNewPlanFromContext();
          const b = m_year.value;
          guideCtx.year = 2040; startNewPlanFromContext();
          console.log(JSON.stringify({{ a, b, c: m_year.value }}));
        """)
        assert out == {"a": [str(year), str(year)], "b": str(year), "c": "2040"}


def test_markup_has_no_fixed_default_year():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert not re.search(r'id="(holiday_year|m_year)"[^>]*value="2026"', html)


# ---- the forms are cleared after a successful save only ----

@needs_node
def test_customer_form_is_cleared_after_success_and_kept_after_failure():
    out = _g("""
      c_active_gen.checked = true; customer_catalog_vehicle.value = "3";
      const snap = () => [c_name.value, c_addr.value, c_dist.value, c_active_gen.checked, customer_catalog_vehicle.value];
      failNext = true; await createCustomer(); const failed = snap();
      await createCustomer(); const ok = snap();
      console.log(JSON.stringify({ failed, ok }));
    """)
    assert out["failed"] == ["Alpha", "Street 1", "5", True, "3"]
    assert out["ok"] == ["", "", "", True, "3"]


@needs_node
def test_refuel_form_is_cleared_after_success_and_kept_after_failure():
    out = _g("""
      r_foreign.checked = true;
      const snap = () => [r_liters.value, r_price.value, r_city.value, r_odo.value, r_foreign.checked, r_vehicle.value, r_date.value];
      r_odo.value = "48350";
      failNext = true; await createRefuel(); const failed = snap();
      await createRefuel(); const ok = snap();
      console.log(JSON.stringify({ failed, ok }));
    """)
    assert out["failed"] == ["40", "60", "X", "48350", True, "1", "2026-03-09"]
    assert out["ok"] == ["", "", "", "", False, "1", "2026-03-09"]
