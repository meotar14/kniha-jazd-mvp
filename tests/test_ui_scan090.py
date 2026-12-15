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


# ------------------------------------------------------------------ B: scanReceipt, errors, stale answers, 401, photo reduction, draft list

REQ_STUBS = """
const calls = []; let handler = null;
function resp(status, body, headers = {}) { return { ok: status >= 200 && status < 300, status, headers: { get: k => headers[k] ?? headers[String(k).toLowerCase()] ?? null }, text: async () => (typeof body === "string" ? body : JSON.stringify(body)), clone() { return this; } }; }
const DRAFT = (over = {}) => ({ page: 1, index: 1,
  fields: { refuel_date: "2026-12-03", liters: 41.23, total_price_eur: 69.4, location_city: "Bratislava", is_foreign: null },
  seen: { date_text: "3.12.2026", quantity_text: "41,23 l", unit_price_text: "1,683", total_text: "69,40", currency: "EUR", fuel_type: "Diesel", country_printed: null },
  marks: { date: "ok", liters: "ok", unit_price: "ok", total: "ok", country: "ok" }, reasons: {}, warnings: [], possible_duplicate: null, ...over });
const OK = (drafts, extra = {}) => resp(200, { drafts, non_fuel_skipped: 0, pages: 1, page_errors: [], ...extra });
async function fetch(path, cfg) { calls.push({ path, cfg }); return handler(path, cfg); }
const timers = []; let nextTimer = 1;
globalThis.setInterval = (fn, ms) => { timers.push({ id: nextTimer, fn, ms, live: true }); return nextTimer++; };
globalThis.clearInterval = id => { const t = timers.find(x => x.id === id); if (t) t.live = false; };
const tick = () => timers.filter(t => t.live).forEach(t => t.fn());
const file = (type = "image/jpeg", size = 1000, name = "a.jpg") => ({ type, size, name });
const flush = () => new Promise(r => setTimeout(r, 0));
const dis = () => ["r_vehicle", "r_date", "r_liters", "r_price", "r_city", "r_foreign", "r_odo", "r_save", "scan_btn"].map(id => document.getElementById(id).disabled);
handler = async () => OK([DRAFT()]);
"""


def runq(scenario, names=None, extra=""):
    return run("syncScanFeature();\n" + scenario, REQ_STUBS + extra, names=["createRefuel"] + (names or []))


def test_scan_goes_through_apifetch_and_runguarded_never_callapi_or_multipart():
    src = extract_function(SCRIPT, "scanRun") + extract_function(SCRIPT, "scanReceipt")
    assert "apiFetch(" in src and 'runGuarded("refuelScan"' in src
    assert "callApi" not in src and "FormData" not in src and "canvas" not in src.lower()


@needs_node
def test_original_file_is_the_raw_body_with_its_content_type_and_the_selected_vehicle():
    out = runq("""
      const f = file("application/pdf", 5000, "m.pdf");
      await scanReceipt(f);
      r_vehicle.value = ""; await scanReceipt(file("image/png")); 
      console.log(JSON.stringify({ n: calls.length, p: calls[0].path, m: calls[0].cfg.method, ct: calls[0].cfg.headers["Content-Type"], same: calls[0].cfg.body === f, p2: calls[1].path, ct2: calls[1].cfg.headers["Content-Type"] }));
    """)
    assert out == {"n": 2, "p": "/refuels/scan?vehicle_id=1", "m": "POST", "ct": "application/pdf", "same": True, "p2": "/refuels/scan", "ct2": "image/png"}


@needs_node
def test_fields_and_save_are_disabled_while_scanning_with_a_busy_line_and_seconds_and_come_back():
    out = runq("""
      let release; handler = () => new Promise(r => { release = () => r(OK([DRAFT(), DRAFT({ page: 2 })])); });
      let clock = 1000; Date.now = () => clock;
      const p = scanReceipt(file()); await flush();
      const during = dis(), busy = document.getElementById("scan_busy");
      clock += 7000; tick();
      const text = busy.textContent, shown = !busy.hidden, cancel = !!document.getElementById("scan_cancel");
      release(); await p;
      console.log(JSON.stringify({ during, text, shown, cancel, after: dis(), hidden: document.getElementById("scan_busy").hidden, timersLive: timers.filter(t => t.live).length }));
    """)
    assert all(out["during"]) and out["shown"] and out["cancel"]
    assert re.search(r"Čítam bloček", out["text"]) and "7 s" in out["text"]
    assert not any(out["after"]) and out["hidden"] and out["timersLive"] == 0


@needs_node
def test_stale_answers_are_dropped_after_close_vehicle_change_and_a_new_scan():
    out = runq("""
      const res = {};
      // closed while scanning
      let rel1; handler = () => new Promise(r => { rel1 = () => r(OK([DRAFT()])); });
      let p = scanReceipt(file()); await flush(); scanReset(); rel1(); await p;
      res.closed = { rows: scan.rows.length, urls: urls.made.length, busy: document.getElementById("scan_busy").hidden, dis: dis().some(Boolean), list: document.getElementById("scan_list").textContent };
      // vehicle change while scanning
      let rel2; handler = () => new Promise(r => { rel2 = () => r(OK([DRAFT()])); });
      p = scanReceipt(file()); await flush(); const sig2 = calls[calls.length - 1].cfg.signal;
      r_vehicle.value = "2"; scanOnFormChanged({ target: r_vehicle, type: "change" }); rel2(); await p;
      res.vehicle = { aborted: sig2.aborted, rows: scan.rows.length, msg: document.getElementById("scan_msg").textContent };
      // a new scan while one runs: the first answer (late) is dropped, the second one counts
      const rels = []; handler = () => new Promise(r => { rels.push(r); });
      const first = scanReceipt(file("image/jpeg", 1, "one.jpg")); await flush(); const sigA = calls[calls.length - 1].cfg.signal;
      const second = scanReceipt(file("image/jpeg", 2, "two.jpg")); await flush();
      res.aborted = sigA.aborted;
      rels[0](OK([DRAFT({ page: 1 }), DRAFT({ page: 2 }), DRAFT({ page: 3 })])); rels[1](OK([DRAFT({ page: 9 })]));
      await first; await second;
      res.newscan = { rows: scan.rows.length, page: scan.rows[0] && scan.rows[0].draft.page };
      console.log(JSON.stringify(res));
    """)
    assert out["closed"] == {"rows": 0, "urls": 0, "busy": True, "dis": False, "list": ""}
    assert out["vehicle"]["aborted"] is True and out["vehicle"]["rows"] == 0 and "vozidlo" in out["vehicle"]["msg"]
    assert out["aborted"] is True and out["newscan"] == {"rows": 1, "page": 9}


@needs_node
def test_a_401_opens_the_login_card_keeps_the_typed_work_and_drops_the_answer():
    out = runq("""
      r_liters.value = "12.5"; r_city.value = "Nitra"; r_foreign.checked = true;
      handler = async () => resp(401, { detail: "Treba sa prihlásiť." });
      await scanReceipt(file());
      const first = { cards: loginCards, rows: scan.rows.length, liters: r_liters.value, city: r_city.value, foreign: r_foreign.checked, dis: dis().some(Boolean),
        msg: document.getElementById("scan_msg").textContent, list: document.getElementById("scan_list").textContent };
      handler = async () => OK([DRAFT()]); await scanReceipt(file());   // the user presses again after the login
      console.log(JSON.stringify({ ...first, again: scan.rows.length, liters2: r_liters.value }));
    """)
    assert out["cards"] == 1 and out["rows"] == 0 and out["liters"] == "12.5" and out["city"] == "Nitra" and out["foreign"] is True and out["dis"] is False
    assert "prihlás" in out["msg"].lower() and out["list"] == "" and out["again"] == 1


ERRORS = [
    (400, {"detail": "Súbor je prázdny."}, "Súbor je prázdny."),
    (413, {"detail": "x"}, "Súbor je príliš veľký (najviac 8 MB)."),
    (415, {"detail": "x"}, "Podporované sú len fotky JPEG, PNG, WebP a súbory PDF."),
    (422, {"detail": "PDF má viac ako 8 strán."}, "PDF má viac ako 8 strán."),
    (422, {"detail": "Bločkov je príliš veľa, rozdeľ sken."}, "Bločkov je príliš veľa, rozdeľ sken."),
    (502, {"detail": "Čítanie bločkov nie je správne nastavené."}, "Čítanie bločkov nie je správne nastavené."),
    (502, {"detail": "Služba čítania bločkov nemá kredit."}, "Služba čítania bločkov nemá kredit."),
    (502, {"detail": "Odpoveď sa nepodarilo spracovať, skús to znova."}, "Odpoveď sa nepodarilo spracovať, skús to znova."),
    (503, {"detail": "Služba čítania bločkov je preťažená, skús to neskôr."}, "Služba čítania bločkov je preťažená, skús to neskôr."),
    (504, {"detail": "Čítanie bločku trvalo príliš dlho, skús to znova."}, "Čítanie bločku trvalo príliš dlho, skús to znova."),
    (500, "Internal Server Error", "Čítanie bločku sa nepodarilo, skús to znova."),
    (502, "<html><body>Bad gateway</body></html>", "Čítanie bločku sa nepodarilo, skús to znova."),
    (502, {"detail": {"nested": [1, 2]}}, "Čítanie bločku sa nepodarilo, skús to znova."),
]


@needs_node
def test_every_error_status_is_plain_slovak_next_to_the_button_and_leaves_the_dialog_usable():
    for status, body, expected in ERRORS:
        out = runq(f"""
          r_liters.value = "33"; r_date.value = "2026-12-09";
          handler = async () => resp({status}, {json.dumps(body)});
          await scanReceipt(file());
          const msg = document.getElementById("scan_msg");
          console.log(JSON.stringify({{ text: msg.textContent, role: msg.getAttribute("role"), liters: r_liters.value, date: r_date.value, dis: dis().some(Boolean), btn: !!document.getElementById("scan_btn"), rows: scan.rows.length, announced: announced.length }}));
        """)
        assert out["text"] == expected, (status, body, out)
        assert out["role"] == "alert" and out["liters"] == "33" and out["date"] == "2026-12-09" and out["dis"] is False and out["rows"] == 0
        assert "{" not in out["text"] and "Traceback" not in out["text"]


@needs_node
def test_network_error_and_a_cancel_by_the_user():
    out = runq("""
      handler = async () => { throw new TypeError("Failed to fetch"); };
      await scanReceipt(file());
      const net = document.getElementById("scan_msg").textContent;
      handler = (path, cfg) => new Promise((res, rej) => cfg.signal.addEventListener("abort", () => rej(new DOMException("x", "AbortError"))));
      const p = scanReceipt(file()); await flush();
      document.getElementById("scan_cancel").click(); await p;
      console.log(JSON.stringify({ net, cancelled: document.getElementById("scan_msg").textContent, dis: dis().some(Boolean), rows: scan.rows.length }));
    """)
    assert out == {"net": "Spojenie so serverom zlyhalo.", "cancelled": "Čítanie bločku bolo zrušené.", "dis": False, "rows": 0}


@needs_node
def test_429_counts_down_disables_the_button_and_never_retries_by_itself():
    out = runq("""
      handler = async () => resp(429, { detail: "Čítanie je práve zaneprázdnené, skús to o chvíľu.", retry_after: 3, busy: true }, { "Retry-After": "3" });
      await scanReceipt(file());
      const s = [];
      const snap = () => s.push({ msg: document.getElementById("scan_msg").textContent, wait: document.getElementById("scan_wait").textContent, btn: document.getElementById("scan_btn").disabled });
      snap(); tick(); snap(); tick(); tick(); snap(); tick(); snap();
      // the global failure budget 429 (no busy key) is the same wait; the header is used when the body has no retry_after
      handler = async () => resp(429, { detail: "Príliš veľa neúspešných pokusov." }, { "Retry-After": "5" });
      await scanReceipt(file()); const b = { msg: document.getElementById("scan_msg").textContent, btn: document.getElementById("scan_btn").disabled };
      console.log(JSON.stringify({ s, b, calls: calls.length, timers: timers.filter(t => t.live).length }));
    """)
    s = out["s"]
    assert s[0]["msg"] == "Čítanie je práve zaneprázdnené, skús to o 3 s." and s[0]["wait"] == "3 s" and s[0]["btn"] is True
    assert s[1]["wait"] == "2 s" and s[1]["btn"] is True
    assert s[2]["btn"] is False and s[2]["wait"] == "" and s[3]["btn"] is False
    assert out["b"]["msg"] == "Príliš veľa neúspešných pokusov. Skús to o 5 s." and out["b"]["btn"] is True and out["calls"] == 2


@needs_node
def test_404_hides_the_button_and_refreshes_the_features():
    out = runq("""
      handler = async (path) => path === "/auth/session" ? resp(200, { role: "admin", name: "x", features: { scan: false } }) : resp(404, { detail: "Čítanie bločkov nie je zapnuté." });
      r_liters.value = "8";
      await scanReceipt(file());
      console.log(JSON.stringify({ btn: !!document.getElementById("scan_btn"), features: auth.session.features, liters: r_liters.value, paths: calls.map(c => c.path) }));
    """)
    assert out == {"btn": False, "features": {"scan": False}, "liters": "8", "paths": ["/refuels/scan?vehicle_id=1", "/auth/session"]}


@needs_node
def test_unsupported_empty_and_oversize_pdf_are_refused_before_any_request():
    out = runq("""
      const res = [];
      for (const f of [file("image/heic", 100), file("", 100), file("image/jpeg", 0), file("application/pdf", 9 * 1024 * 1024)]) {
        await scanReceipt(f); res.push(document.getElementById("scan_msg").textContent);
      }
      console.log(JSON.stringify({ res, calls: calls.length }));
    """)
    assert out["calls"] == 0
    assert out["res"][0] == out["res"][1] == "Podporované sú len fotky JPEG, PNG, WebP a súbory PDF."
    assert out["res"][2] == "Súbor je prázdny."
    assert out["res"][3] == "PDF má viac ako 8 MB. Rozdeľ ho na menšie súbory, PDF sa v prehliadači nezmenšuje."


@needs_node
def test_only_a_photo_over_the_cap_is_reduced_stepwise_to_jpeg_and_a_small_photo_never_touches_a_canvas():
    out = runq("""
      const tried = []; const MB = 1024 * 1024;
      const env = { decode: async f => ({ width: 6000, height: 4000 }), render: async (bmp, w, h) => { tried.push([w, h]); return { size: Math.round(w * h * 1.0), type: "image/jpeg" }; } };
      const big = file("image/png", 12 * MB, "big.png");
      const blob = await scanShrinkPhoto(big, env);
      const failEnv = { decode: async () => { throw new Error("no"); }, render: async () => ({ size: 1 }) };
      let fail = null; try { await scanShrinkPhoto(big, failEnv); } catch (e) { fail = e.scanMessage; }
      const stubbornEnv = { decode: async () => ({ width: 6000, height: 4000 }), render: async () => ({ size: 20 * MB, type: "image/jpeg" }) };
      let stubborn = null; try { await scanShrinkPhoto(big, stubbornEnv); } catch (e) { stubborn = e.scanMessage; }
      console.log(JSON.stringify({ tried, size: blob.size, type: blob.type, fail, stubborn }));
    """)
    sides = [max(t) for t in out["tried"]]
    assert sides == sorted(sides, reverse=True) and len(sides) >= 2 and len(set(sides)) == len(sides) and sides[0] <= 4096
    assert out["size"] <= 8 * 1024 * 1024 and out["type"] == "image/jpeg"
    assert out["fail"] == "Túto fotku sa nepodarilo zmenšiť, prehliadač ju nevie otvoriť. Nahraj menšiu fotku alebo PDF."
    assert out["stubborn"].startswith("Fotku sa nepodarilo zmenšiť")
    env = extract_function(SCRIPT, "scanBrowserEnv")
    assert '"image/jpeg", 0.85' in env and re.search(r'fillStyle = "#(fff|ffffff)"', env) and "fillRect" in env
    # the reduction is used only above the cap, and the body stays the blob with a JPEG type
    run_src = extract_function(SCRIPT, "scanRun")
    assert re.search(r"size > SCAN\.maxBytes", run_src)


@needs_node
def test_photo_over_the_cap_is_sent_reduced_and_a_photo_under_the_cap_untouched():
    out = runq("""
      const MB = 1024 * 1024; let used = 0;
      scanBrowserEnv = () => ({ decode: async () => ({ width: 3000, height: 2000 }), render: async (b, w, h) => { used += 1; return { size: 2 * MB, type: "image/jpeg" }; } });
      const small = file("image/jpeg", 3 * MB); await scanReceipt(small);
      const afterSmall = { used, same: calls[0].cfg.body === small };
      await scanReceipt(file("image/png", 10 * MB, "p.png"));
      console.log(JSON.stringify({ afterSmall, used, ct: calls[1].cfg.headers["Content-Type"], size: calls[1].cfg.body.size }));
    """)
    assert out == {"afterSmall": {"used": 0, "same": True}, "used": 1, "ct": "image/jpeg", "size": 2 * 1024 * 1024}


@needs_node
def test_the_draft_list_summary_rows_chips_and_page_errors():
    out = runq("""
      const drafts = [DRAFT({ page: 1 }), DRAFT({ page: 1, index: 2, marks: { date: "ok", liters: "check", unit_price: "ok", total: "ok", country: "ok" }, reasons: { liters: "x" } }),
        DRAFT({ page: 2, possible_duplicate: { refuel_id: 12, month_plan_id: 7 } }), DRAFT({ page: 3, seen: { date_text: null, quantity_text: null, unit_price_text: null, total_text: null, currency: null, fuel_type: null, country_printed: null } }),
        DRAFT({ page: 3, index: 2 }), DRAFT({ page: 3, index: 3 }), DRAFT({ page: 3, index: 4 })];
      handler = async () => OK(drafts, { non_fuel_skipped: 2, pages: 3, page_errors: [{ page: 2, detail: "x" }, { page: 4, detail: "y" }] });
      await scanReceipt(file("application/pdf", 100));
      const list = document.getElementById("scan_list");
      const rows = list.byTag("tr").slice(1).map(tr => tr.byTag("td").map(td => td.textContent));
      const chips = list.byClass("scan-chip").map(c => c.textContent);
      const buttons = list.byTag("button").map(b => b.textContent);
      console.log(JSON.stringify({ summary: document.getElementById("scan_summary").textContent, rows, chips, buttons, errs: list.byClass("scan-page-error").map(e => e.textContent) }));
    """)
    assert out["summary"] == "Našiel som 7 tankovaní, 2 iné bločky preskočené"
    assert out["rows"][0][:4] == ["1", "3.12.2026", "41,23 l", "69,40"] and out["rows"][3][1:4] == ["—", "—", "—"]
    assert out["chips"][:4] == ["nové", "označené na kontrolu", "možný duplikát", "nové"]
    assert out["buttons"].count("Skontrolovať") == 7
    assert out["errs"] == ["Strana 2 sa nepodarilo prečítať, skús ju nahrať znova.", "Strana 4 sa nepodarilo prečítať, skús ju nahrať znova."]


@needs_node
def test_summary_wording_for_counts_and_for_no_receipt():
    out = runq("""
      const words = [];
      for (const [n, m] of [[1, 0], [3, 1], [5, 5], [2, 0]]) {
        handler = async () => OK(Array.from({ length: n }, (_, i) => DRAFT({ index: i + 1 })), { non_fuel_skipped: m });
        await scanReceipt(file()); words.push(document.getElementById("scan_summary").textContent);
      }
      handler = async () => OK([], { non_fuel_skipped: 1, pages: 1 });
      await scanReceipt(file());
      console.log(JSON.stringify({ words, none: document.getElementById("scan_summary").textContent, noButtons: document.getElementById("scan_list").byTag("button").length, noTable: document.getElementById("scan_list").byTag("table").length }));
    """)
    assert out["words"][1:] == ["Našiel som 3 tankovania, 1 iný bloček preskočený", "Našiel som 5 tankovaní, 5 iných bločkov preskočených", "Našiel som 2 tankovania"]
    assert out["none"].startswith("Nenašiel som žiadne tankovanie.") and out["noButtons"] == 0 and out["noTable"] == 0
