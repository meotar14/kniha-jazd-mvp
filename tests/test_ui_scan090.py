"""0.9.0 page: receipt scan in the NEW-refuel dialog (node, fake DOM, no browser, no network).

Functions are cut out of the page by name; the fake DOM (tests/test_ui_scan090_fakedom.py) throws when markup is built from text.
Step A: the feature switch, the button, the hidden file input and the privacy sentence.
"""
import json
import re

from test_ui_scan090_fakedom import FAKE_DOM_JS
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
// round 1 (U4): a scan with unsaved rows asks first; this is "the user presses Nahradiť"
const rescan = async f => { await scanReceipt(f); const y = document.getElementById("scan_replace_yes"); if (y && !document.getElementById("scan_confirm").hidden) { y.click(); for (let i = 0; i < 4; i++) await flush(); } };
const dis = () => ["r_vehicle", "r_date", "r_liters", "r_price", "r_city", "r_foreign", "r_odo", "r_save", "scan_btn"].map(id => document.getElementById(id).disabled);
handler = async () => OK([DRAFT()]);
"""


def runq(scenario, names=None, extra=""):
    return run("syncScanFeature();\n" + scenario, REQ_STUBS + extra, names=["createRefuel"] + (names or []))


def test_scan_goes_through_apifetch_and_runguarded_never_callapi_or_multipart():
    src = extract_function(SCRIPT, "scanRun") + extract_function(SCRIPT, "scanStart")
    assert "apiFetch(" in src and "runGuarded(`refuelScan#" in src   # round 1 (U10): one key per scan, the literal key of 0.9.0 let a replaced scan release the next one's
    assert "callApi" not in src and "FormData" not in src and "canvas" not in src.lower()


@needs_node
def test_original_file_is_the_raw_body_with_its_content_type_and_the_selected_vehicle():
    out = runq("""
      const f = file("application/pdf", 5000, "m.pdf");
      await scanReceipt(f);
      r_vehicle.value = ""; await rescan(file("image/png")); 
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
    # round 1 (U2): two receipts come back as a list, and with only the list shown the save button (index 7) stays off by design
    assert not any(out["after"][:7]) and out["after"][7] is True and not out["after"][8] and out["hidden"] and out["timersLive"] == 0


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
    (413, {"detail": "Súbor je príliš veľký (najviac 12 MB)."}, "Súbor je príliš veľký (najviac 12 MB)."),   # round 1 (U6): the server's text, its cap is configurable
    (403, {"detail": "Najprv si zmeň heslo."}, "Najprv si zmeň heslo."),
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
    assert s[0]["msg"] == "Čítanie je práve zaneprázdnené, skús to o chvíľu."   # page round 3 (PG7-3): the seconds are shown once, by the countdown next to the button
    assert s[0]["msg"] == s[0]["msg"] and s[0]["wait"] == "3 s" and s[0]["btn"] is True
    assert s[1]["wait"] == "2 s" and s[1]["btn"] is True
    assert s[2]["btn"] is False and s[2]["wait"] == "" and s[3]["btn"] is False
    assert out["b"]["msg"] == "Príliš veľa neúspešných pokusov." and out["b"]["btn"] is True and out["calls"] == 2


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
def test_404_says_so_on_the_dialog_line_even_though_the_button_is_gone_and_stays_visible_when_the_server_still_says_on():
    out = runq("""
      handler = async (path) => path === "/auth/session" ? resp(200, { role: "admin", name: "x", features: { scan: false } }) : resp(404, { detail: "x" });
      await scanReceipt(file());
      const gone = { btn: !!document.getElementById("scan_btn"), announced: announced.slice() };
      syncScanFeature(); auth.session.features = { scan: true, scan_host: "api.mistral.ai" }; syncScanFeature();
      handler = async (path) => path === "/auth/session" ? resp(200, { role: "admin", name: "x", features: { scan: true, scan_host: "api.mistral.ai" } }) : resp(404, { detail: "x" });
      await scanReceipt(file());
      console.log(JSON.stringify({ gone, still: { btn: !!document.getElementById("scan_btn"), msg: document.getElementById("scan_msg").textContent } }));
    """)
    assert out["gone"] == {"btn": False, "announced": ["Čítanie bločkov nie je zapnuté."]}
    assert out["still"] == {"btn": True, "msg": "Čítanie bločkov nie je zapnuté."}


@needs_node
def test_unsupported_empty_and_oversize_pdf_are_refused_before_any_request():
    out = runq("""
      const res = [];
      for (const f of [file("image/heic", 100), file("", 100, "a.bin"), file("image/jpeg", 0)]) {
        await scanReceipt(f); res.push(document.getElementById("scan_msg").textContent);
      }
      console.log(JSON.stringify({ res, calls: calls.length }));
    """)
    # round 1: an empty type is read by extension (U7, so the file is named a.bin here), and a PDF over 8 MB is no longer refused by the page (U6, the server decides)
    assert out["calls"] == 0
    assert out["res"][0] == out["res"][1] == "Podporované sú len fotky JPEG, PNG, WebP a súbory PDF."
    assert out["res"][2] == "Súbor je prázdny."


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
      await rescan(file("image/png", 10 * MB, "p.png"));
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
        await rescan(file()); words.push(document.getElementById("scan_summary").textContent);
      }
      handler = async () => OK([], { non_fuel_skipped: 1, pages: 1 });
      await rescan(file());
      console.log(JSON.stringify({ words, none: document.getElementById("scan_summary").textContent, noButtons: document.getElementById("scan_list").byTag("button").length, noTable: document.getElementById("scan_list").byTag("table").length }));
    """)
    assert out["words"][1:] == ["Našiel som 3 tankovania, 1 iný bloček preskočený", "Našiel som 5 tankovaní, 5 iných bločkov preskočených", "Našiel som 2 tankovania"]
    assert out["none"].startswith("Nenašiel som žiadne tankovanie.") and out["noButtons"] == 0 and out["noTable"] == 0


# ------------------------------------------------------------------ C: rows, marks, readout, receipt view, save flow, closing, hostile text

ROW_STUBS = """
const saves = []; let saveFail = null; const flashed = [];
async function callApi(path, method, body) { if (method !== "GET") saves.push({ path, method, body }); if (saveFail) throw saveFail; return { id: 99, month_plan_id: 7 }; }
function show() {} function flashSaved(t) { flashed.push(t); } function showError(e) { announced.push("ERR " + (e.message || e)); }
async function loadRefuelsByMonth() {} function announceRefuelElsewhere() {}
const list_mid_refuels = { value: "" }; function restoreFocusAfterDialog() {}
let modalOpener = null;
const CHECK = { date: "ok", liters: "check", unit_price: "ok", total: "ok", country: "ok" };
const seenText = id => { const e = document.getElementById(id); return e ? e.textContent : null; };
const noteOf = id => { const m = fieldState.marks.find(x => x.input.id === id); return m ? { text: m.note.textContent, cls: m.note.className, input: m.input.className, title: m.note.getAttribute("title"), inputTitle: m.input.getAttribute("title") } : null; };
const vals = () => ({ date: r_date.value, liters: r_liters.value, price: r_price.value, city: r_city.value, foreign: r_foreign.checked });
const listText = () => document.getElementById("scan_list").textContent;
const draftEl = () => document.getElementById("scan_draft");
"""


def runc(scenario, names=None, extra=""):
    return run("syncScanFeature();\n" + scenario, REQ_STUBS + ROW_STUBS + extra,
               names=["createRefuel", "closeModalById", "modalKeydown", "onFieldEdited", "markFieldError", "clearFieldMark"] + (names or []))


@needs_node
def test_one_draft_opens_at_once_and_loads_the_existing_inputs_with_amber_marks():
    out = runc("""
      handler = async () => OK([DRAFT({ marks: CHECK, reasons: { liters: "Litre × cena sa nerovnajú sume." } })]);
      await scanReceipt(file());
      console.log(JSON.stringify({ v: vals(), date: noteOf("r_date"), liters: noteOf("r_liters"), price: noteOf("r_price"), city: noteOf("r_city"), shown: !draftEl().hidden, listHidden: document.getElementById("scan_table_box").hidden, summaryShown: !document.getElementById("scan_list").hidden && !!document.getElementById("scan_summary"),
        focus: document.activeElement && document.activeElement.id }));
    """)
    assert out["v"] == {"date": "2026-12-03", "liters": "41.23", "price": "69.4", "city": "Bratislava", "foreign": False}
    assert out["date"]["text"] == "z bločku" and "scan-ok" in out["date"]["input"]
    assert out["liters"]["text"] == "z bločku – skontroluj" and out["liters"]["title"] == out["liters"]["inputTitle"] == "Litre × cena sa nerovnajú sume." and "scan-check" in out["liters"]["input"] and "scan-check" in out["liters"]["cls"]
    assert out["shown"] is True and out["listHidden"] is True and out["summaryShown"] is True and out["focus"] == "r_date"


@needs_node
def test_choosing_a_row_loads_it_and_a_missing_field_is_emptied_never_the_value_of_the_previous_row():
    out = runc("""
      const two = [DRAFT({ page: 1 }), DRAFT({ page: 2, fields: { refuel_date: "2026-12-05", liters: null, total_price_eur: null, location_city: null, is_foreign: null },
        marks: { date: "check", liters: "missing", unit_price: "missing", total: "missing", country: "ok" } })];
      handler = async () => OK(two);
      await scanReceipt(file("application/pdf", 10));
      const afterScan = vals();
      document.getElementById("scan_list").byTag("button")[0].click();
      const a = vals();
      r_odo.value = "123456";
      scanShowList(true);
      document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[1].click();
      console.log(JSON.stringify({ afterScan, a, b: vals(), liters: noteOf("r_liters"), price: noteOf("r_price"), city: noteOf("r_city"), date: noteOf("r_date"), odo: r_odo.value }));
    """)
    assert out["afterScan"]["liters"] == "" and out["a"]["liters"] == "41.23"
    assert out["b"] == {"date": "2026-12-05", "liters": "", "price": "", "city": "", "foreign": False}
    assert out["liters"]["text"] == "chýba" and out["price"]["text"] == "chýba" and out["city"]["text"] == "chýba" and "scan-missing" in out["liters"]["input"]
    assert out["date"]["text"].startswith("z bločku – skontroluj") and out["odo"] == ""   # round 1 (U2): the odometer typed on row A never travels to row B


@needs_node
def test_is_foreign_is_only_ever_set_to_true_by_a_scan_and_null_or_false_leave_it_alone():
    out = runc("""
      const fr = DRAFT({ fields: { refuel_date: "2026-12-03", liters: 10, total_price_eur: 20, location_city: "Wien", is_foreign: true }, seen: { ...DRAFT().seen, country_printed: "AT" } });
      const nul = DRAFT({ page: 2 });
      const fal = DRAFT({ page: 3, fields: { ...DRAFT().fields, is_foreign: false } });   // never sent by the server; if it were, it is not trusted
      handler = async () => OK([fr, nul, fal]);
      await scanReceipt(file("application/pdf", 10));
      const btn = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i];
      const res = [];
      btn(0).click(); res.push([r_foreign.checked, noteOf("r_foreign") && noteOf("r_foreign").text]);
      scanShowList(true); btn(1).click(); res.push([r_foreign.checked, noteOf("r_foreign")]);       // back to what the user had (unchecked)
      scanShowList(true); r_foreign.checked = true; btn(2).click(); res.push([r_foreign.checked]);   // page round 2 (PG1): a tick set by hand on the list never reaches a row that is not foreign
      console.log(JSON.stringify({ res }));
    """)
    assert out["res"] == [[True, "z bločku"], [False, None], [False]]


@needs_node
def test_the_readout_shows_the_printed_values_the_server_reasons_and_warnings_and_a_duplicate_hint_that_never_blocks():
    out = runc("""
      const d = DRAFT({ marks: { date: "ok", liters: "check", unit_price: "check", total: "ok", country: "check" },
        reasons: { liters: "Litre × cena sa nerovnajú sume.", unit_price: "Cena za liter je mimo rozsahu." },
        warnings: [{ code: "arithmetic_mismatch", text: "Litre × cena za liter sa nerovnajú sume, skontroluj bloček." }, { code: "currency_CZK", text: "Mena je CZK, cena sa nepredvyplnila." }],
        possible_duplicate: { refuel_id: 12, month_plan_id: 7 } });
      handler = async () => OK([d]);
      await scanReceipt(file());
      const el = draftEl();
      console.log(JSON.stringify({ text: el.textContent, kv: el.byClass("scan-kv").map(k => k.textContent), compare: el.byClass("scan-compare").map(c => c.textContent), compareTitle: el.byClass("scan-compare")[0].getAttribute("title"), save: r_save.disabled,
        notes: el.byClass("scan-note-item").map(n => n.textContent), checkClass: el.byClass("scan-kv").map(k => k.className) }));
    """)
    assert "Z bločku" in out["text"] and out["compare"] == ["Porovnaj hodnoty s bločkom."]
    kv = " | ".join(out["kv"])
    for expected in ("3.12.2026", "41,23 l", "1,683", "69,40", "EUR", "Diesel"):
        assert expected in kv
    notes = [n for n in out["notes"] if n]   # the empty li is the hidden plan warning
    assert notes == ["Tankovanie s týmto dátumom a litrami už existuje."]   # 0.9.2: only the duplicate sentence is a visible bullet, the server sentences are the title of the amber line
    for sentence in ("Litre × cena sa nerovnajú sume.", "Litre × cena za liter sa nerovnajú sume, skontroluj bloček.", "Mena je CZK, cena sa nepredvyplnila."):
        assert sentence in out["compareTitle"]
    assert out["save"] is False   # the duplicate hint never blocks the save
    assert any("check" in c for c in out["checkClass"])


@needs_node
def test_duplicate_hint_counts_only_for_the_vehicle_that_was_scanned_and_the_plan_warning_follows_date_and_vehicle():
    out = runc("""
      handler = async () => OK([DRAFT({ possible_duplicate: { refuel_id: 12, month_plan_id: 7 } }), DRAFT({ page: 2 })]);
      await scanReceipt(file("application/pdf", 10));
      const chip = () => document.getElementById("scan_list").byClass("scan-chip").map(c => c.textContent);
      const res = { c1: chip() };
      r_vehicle.value = "2"; scanOnFormChanged({ target: r_vehicle, type: "change" }); res.c2 = chip();
      r_vehicle.value = "1"; scanOnFormChanged({ target: r_vehicle, type: "change" });
      document.getElementById("scan_list").byTag("button")[0].click();
      const warn = () => { const w = document.getElementById("scan_plan_warning"); return w ? [w.textContent, w.hidden] : null; };
      res.w1 = warn();
      r_date.value = "2026-11-03"; scanOnFormChanged({ target: r_date, type: "input" }); res.w2 = warn();
      r_date.value = "2026-12-20"; scanOnFormChanged({ target: r_date, type: "input" }); res.w3 = warn();
      r_vehicle.value = "2"; scanOnFormChanged({ target: r_vehicle, type: "change" }); res.w4 = warn();
      res.dupNote = draftEl().byClass("scan-note-item").map(n => n.textContent).some(t => /už existuje/.test(t));
      console.log(JSON.stringify(res));
    """)
    assert out["c1"] == ["možný duplikát", "nové"] and out["c2"] == ["nové", "nové"]
    assert out["w1"][1] is True   # plan for vehicle 1 in 2026-12 exists
    assert out["w2"] == ["Pre tento mesiac nemáš plán, tankovanie sa možno neuloží.", False]
    assert out["w3"][1] is True and out["w4"][0].startswith("Pre tento mesiac nemáš plán") and out["w4"][1] is False
    assert out["dupNote"] is False


@needs_node
def test_receipt_is_a_thumbnail_of_the_original_with_zoom_or_a_pdf_link_to_the_page_and_the_urls_are_revoked_on_close():
    out = runc("""
      handler = async () => OK([DRAFT({ page: 2 }), DRAFT({ page: 3 })]);
      await scanReceipt(file("image/jpeg", 10));
      document.getElementById("scan_list").byTag("button")[0].click();
      const img = draftEl().byTag("img")[0], thumb = draftEl().byClass("scan-thumb")[0];
      const res = { img: img.getAttribute("src"), made: urls.made.slice(), zoom0: thumb.className };
      thumb.click(); res.zoom1 = thumb.className; res.pressed = thumb.getAttribute("aria-pressed");
      scanShowList(); await rescan(file("application/pdf", 10, "x.pdf"));
      document.getElementById("scan_list").byTag("button")[1].click();
      const a = draftEl().byTag("a")[0];
      res.pdf = { href: a.getAttribute("href"), target: a.getAttribute("target"), rel: a.getAttribute("rel"), imgs: draftEl().byTag("img").length, text: a.textContent };
      res.revokedAfterNew = urls.revoked.slice();
      closeModalById("modal_refuel"); document.getElementById("scan_confirm_leave").click();   // round 1 (U3): only the explicit button closes
      res.revokedAfterClose = urls.revoked.slice(); res.made2 = urls.made.slice();
      console.log(JSON.stringify(res));
    """)
    assert out["img"] == out["made"][0] == "blob:fake/1" and "zoomed" not in out["zoom0"] and "zoomed" in out["zoom1"] and out["pressed"] == "true"
    assert out["pdf"] == {"href": "blob:fake/2#page=3", "target": "_blank", "rel": "noopener", "imgs": 0, "text": "Otvoriť stranu 3 bločku (PDF)"}
    assert out["revokedAfterNew"] == ["blob:fake/1"]
    assert sorted(out["revokedAfterClose"]) == ["blob:fake/1", "blob:fake/2"] and out["made2"] == ["blob:fake/1", "blob:fake/2"]


@needs_node
def test_save_marks_the_row_saved_returns_to_the_list_and_next_opens_the_next_unsaved_row_and_any_row_can_be_skipped():
    out = runc("""
      handler = async () => OK([DRAFT({ page: 1 }), DRAFT({ page: 2 }), DRAFT({ page: 3 })]);
      await scanReceipt(file("application/pdf", 10));
      const chips = () => document.getElementById("scan_list").byClass("scan-chip").map(c => c.textContent);
      const res = {};
      document.getElementById("scan_list").byTag("button")[0].click();
      await createRefuel();
      res.afterSave = { chips: chips(), open: document.getElementById("modal_refuel").hasAttribute("closed"), saves: saves.length, body: saves[0].body, listShown: !document.getElementById("scan_table_box").hidden, draftHidden: draftEl().hidden, fields: vals(), msg: document.getElementById("scan_msg").textContent };
      document.getElementById("scan_next").click();     // Ďalší: the next unsaved row after the one just done
      res.next = { date: r_date.value, page: scan.current };
      document.getElementById("scan_skip").click();      // skipped
      res.afterSkip = chips();
      document.getElementById("scan_next").click();
      await createRefuel();                              // the last unsaved row: nothing is left, the dialog closes as before
      res.end = { chips: chips(), closed: activeModalId === null, rows: scan.rows.length };
      console.log(JSON.stringify(res));
    """)
    a = out["afterSave"]
    assert a["chips"] == ["uložené", "nové", "nové"] and a["saves"] == 1 and a["listShown"] is True and a["draftHidden"] is True
    assert a["body"]["refuel_date"] == "2026-12-03" and a["body"]["liters"] == 41.23 and a["body"]["is_foreign"] is False and "Zostávajú 2" in a["msg"]
    assert out["next"]["page"] == 1 and out["afterSkip"] == ["uložené", "preskočené", "nové"]
    assert out["end"] == {"chips": [], "closed": True, "rows": 0}


@needs_node
def test_a_failed_save_keeps_the_row_open_with_the_values():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]);
      await scanReceipt(file("application/pdf", 10));
      document.getElementById("scan_list").byTag("button")[0].click();
      saveFail = Object.assign(new Error("Chyba 500"), { status: 500 });
      await createRefuel();
      console.log(JSON.stringify({ current: scan.current, state: scan.rows[0].state, v: vals(), draft: !draftEl().hidden }));
    """)
    assert out["current"] == 0 and out["state"] == "" and out["v"]["liters"] == "41.23" and out["draft"] is True


@needs_node
def test_closing_with_unsaved_rows_asks_once_in_the_page_and_never_with_a_native_dialog():
    out = runc("""
      let native = 0; globalThis.confirm = () => { native += 1; return true; }; globalThis.alert = () => { native += 1; };
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]);
      await scanReceipt(file("application/pdf", 10));
      const res = {};
      modalKeydown({ key: "Escape", preventDefault() {} });                      // Esc
      res.first = { open: activeModalId, ask: document.getElementById("scan_confirm").textContent, shown: !document.getElementById("scan_confirm").hidden, rows: scan.rows.length };
      document.getElementById("scan_confirm_back").click();                       // stay
      res.back = { shown: !document.getElementById("scan_confirm").hidden, open: activeModalId };
      closeModalById("modal_refuel"); res.again = activeModalId;                 // asks again after "Späť"
      closeModalById("modal_refuel"); res.second = { open: activeModalId, rows: scan.rows.length, shown: !document.getElementById("scan_confirm").hidden };   // round 1 (U3): a second Esc only dismisses the question
      closeModalById("modal_refuel"); document.getElementById("scan_confirm_leave").click(); res.closed = { open: activeModalId, rows: scan.rows.length };   // only "Zavrieť aj tak" closes
      // nothing unsaved: closes at once
      activeModalId = "modal_refuel"; syncScanFeature(); handler = async () => OK([DRAFT()]); await scanReceipt(file());
      scan.rows[0].state = "saved"; closeModalById("modal_refuel"); res.nothingUnsaved = activeModalId;
      res.native = native;
      console.log(JSON.stringify(res));
    """)
    assert out["first"]["open"] == "modal_refuel" and out["first"]["shown"] is True and out["first"]["rows"] == 2 and "2" in out["first"]["ask"]
    assert out["back"] == {"shown": False, "open": "modal_refuel"} and out["again"] == "modal_refuel"
    assert out["second"] == {"open": "modal_refuel", "rows": 2, "shown": False}
    assert out["closed"] == {"open": None, "rows": 0} and out["nothingUnsaved"] is None and out["native"] == 0


@needs_node
def test_a_new_scan_replaces_all_scan_fields_of_the_loaded_draft_and_empties_what_it_did_not_find():
    out = runc("""
      handler = async () => OK([DRAFT()]);
      await scanReceipt(file());
      const first = vals();
      handler = async () => OK([DRAFT({ fields: { refuel_date: "2026-12-07", liters: null, total_price_eur: 55.1, location_city: null, is_foreign: null }, marks: { date: "ok", liters: "missing", unit_price: "missing", total: "ok", country: "ok" } })]);
      await rescan(file());
      console.log(JSON.stringify({ first, second: vals(), liters: noteOf("r_liters"), city: noteOf("r_city"), marks: fieldState.marks.length }));
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]);
      await scanReceipt(file("application/pdf", 10));
    """)
    assert out["first"]["liters"] == "41.23"
    assert out["second"] == {"date": "2026-12-07", "liters": "", "price": "55.1", "city": "", "foreign": False}
    assert out["liters"]["text"] == "chýba" and out["city"]["text"] == "chýba"


@needs_node
def test_hostile_text_in_every_field_is_shown_as_text_only():
    out = runc("""
      const evil = ['<img src=x onerror=window.PWNED=1>', '"><script>window.PWNED=2</script>', "javascript:alert(1)", "<b>x</b>"];
      const mkSeen = e => ({ date_text: e, quantity_text: e, unit_price_text: e, total_text: e, currency: e, fuel_type: e, country_printed: e });
      const drafts = evil.map((e, i) => DRAFT({ page: i + 1, seen: mkSeen(e), reasons: { liters: e, date: e }, marks: { date: "check", liters: "check", unit_price: "check", total: "check", country: "check" },
        warnings: [{ code: e, text: e }], fields: { refuel_date: "2026-12-03", liters: 5, total_price_eur: 9, location_city: e, is_foreign: true } }));
      handler = async () => OK(drafts, { page_errors: [{ page: 1, detail: evil[0] }] });
      await scanReceipt(file("application/pdf", 10));
      const walk = () => document.body.all().filter(n => ["IMG", "SCRIPT", "B", "IFRAME"].includes(n.tagName)).length;
      const res = { afterList: walk(), listText: listText().includes("<img") };
      for (let i = 0; i < 4; i++) { scanShowList(); document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i].click(); }
      res.city = r_city.value; res.imgs = document.body.byTag("img").map(n => n.getAttribute("src")); res.walk = walk(); res.draftText = draftEl().textContent.includes("<b>x</b>");
      res.pwned = globalThis.PWNED === undefined;
      console.log(JSON.stringify(res));
    """)
    assert out["afterList"] == 0 and out["walk"] == 0 and out["pwned"] is True
    assert out["city"] == "<b>x</b>" and out["draftText"] is True and out["imgs"] == []   # the strings are there as text; the PDF has no thumbnail


@needs_node
def test_the_edit_refuel_form_has_no_scan_and_the_field_mark_helper_cleans_scan_classes_on_edit():
    out = runc("""
      handler = async () => OK([DRAFT({ marks: CHECK })]);
      await scanReceipt(file());
      const before = noteOf("r_liters");
      r_liters.value = "40"; onFieldEdited({ target: r_liters });
      console.log(JSON.stringify({ before: !!before, after: noteOf("r_liters"), cls: r_liters.className, others: !!noteOf("r_date") }));
    """)
    assert out == {"before": True, "after": None, "cls": "", "others": True}


@needs_node
def test_pure_helpers_next_unsaved_and_no_plan_warning():
    out = run("""
      const rows = s => s.map(x => ({ state: x }));
      console.log(JSON.stringify({
        a: scanNextUnsaved(rows(["saved", "", "", "skipped"]), 1), b: scanNextUnsaved(rows(["", "saved", "saved"]), 0), c: scanNextUnsaved(rows(["saved", "skipped"]), 0),
        d: scanNextUnsaved(rows(["", "saved", ""]), 2), e: scanNextUnsaved(rows(["", "", ""]), -1),
        p1: scanNoPlanWarning("2026-12-03", 1, allPlansCache), p2: scanNoPlanWarning("2026-11-03", 1, allPlansCache), p3: scanNoPlanWarning("2026-12-03", 2, allPlansCache),
        p4: scanNoPlanWarning("", 1, allPlansCache), p5: scanNoPlanWarning("2026-12-03", 0, allPlansCache) }));
    """)
    assert out == {"a": 2, "b": -1, "c": -1, "d": 0, "e": 0, "p1": "", "p2": "Pre tento mesiac nemáš plán, tankovanie sa možno neuloží.", "p3": "Pre tento mesiac nemáš plán, tankovanie sa možno neuloží.", "p4": "", "p5": ""}


@needs_node
def test_one_draft_still_shows_the_summary_and_the_failed_pages_and_the_skipped_count():
    out = runc("""
      handler = async () => OK([DRAFT({ page: 2 })], { non_fuel_skipped: 3, pages: 3, page_errors: [{ page: 1, detail: "x" }, { page: 3, detail: "y" }] });
      await scanReceipt(file("application/pdf", 10));
      const list = document.getElementById("scan_list");
      console.log(JSON.stringify({ hidden: list.hidden, summary: document.getElementById("scan_summary").textContent, errs: list.byClass("scan-page-error").map(e => e.textContent), table: document.getElementById("scan_table_box").hidden, row: scan.current }));
    """)
    assert out == {"hidden": False, "summary": "Našiel som 1 tankovanie, 3 iné bločky preskočené", "table": True, "row": 0,
                   "errs": ["Strana 1 sa nepodarilo prečítať, skús ju nahrať znova.", "Strana 3 sa nepodarilo prečítať, skús ju nahrať znova."]}


@needs_node
def test_nothing_else_can_be_opened_or_scanned_while_a_save_is_in_flight():
    out = runc("""
      handler = async () => OK([DRAFT({ page: 1 }), DRAFT({ page: 2, fields: { ...DRAFT().fields, liters: 9 } })]);
      await scanReceipt(file("application/pdf", 10));
      document.getElementById("scan_list").byTag("button")[0].click();
      let release; callApi = (path, method, body) => new Promise(r => { saves.push({ path, method, body }); release = () => r({ id: 99, month_plan_id: 7 }); });
      const saving = createRefuel(); await flush();
      const buttons = document.getElementById("scan_list").byTag("button");
      document.getElementById("scan_skip").click();
      scanOpenRow(1); await scanReceipt(file());
      const during = { current: scan.current, states: scan.rows.map(r => r.state), liters: r_liters.value, calls: calls.length };
      release(); await saving;
      console.log(JSON.stringify({ during, states: scan.rows.map(r => r.state), saves: saves.length }));
    """)
    assert out["during"] == {"current": 0, "states": ["", ""], "liters": "41.23", "calls": 1} and out["states"] == ["saved", ""] and out["saves"] == 1


@needs_node
def test_the_readout_also_shows_the_city_and_a_row_decides_the_foreign_tick_never_a_click_made_on_a_row_before():
    out = runc("""
      handler = async () => OK([DRAFT()]);
      await scanReceipt(file());
      const city = draftEl().textContent.includes("Bratislava");
      r_foreign.checked = true;                         // a tick left on the row that is being replaced
      handler = async () => OK([DRAFT()]); await rescan(file());   // the new row says nothing about foreign: not ticked (page round 2, PG1)
      const afterRescan = r_foreign.checked;
      const fr = DRAFT({ fields: { ...DRAFT().fields, is_foreign: true } });
      handler = async () => OK([fr, DRAFT({ page: 2 })]); await rescan(file("application/pdf", 10));
      document.getElementById("scan_list").byTag("button")[0].click(); r_foreign.checked = false;   // the user unticks the scan's tick
      scanShowList(false); document.getElementById("scan_list").byTag("button")[1].click();
      console.log(JSON.stringify({ city, afterRescan, afterUntick: r_foreign.checked }));
    """)
    assert out == {"city": True, "afterRescan": False, "afterUntick": False}


# ------------------------------------------------------------------ round 1 corrections after the reviews (U1 to U13)

@needs_node
def test_u1_reset_empties_what_a_loaded_row_and_the_typing_on_top_put_into_the_form_and_only_then():
    out = runc("""
      r_liters.value = "5"; r_city.value = "Zvolen"; r_odo.value = "100";              // a dialog where no scan row was ever loaded keeps its values
      scanReset();
      const untouched = { ...vals(), odo: r_odo.value };
      handler = async () => OK([DRAFT({ fields: { ...DRAFT().fields, is_foreign: true } })]);
      await scanReceipt(file());
      r_odo.value = "123456"; r_city.value = "Typed";                                   // typing on top of the row
      scanReset();
      console.log(JSON.stringify({ untouched, after: { ...vals(), odo: r_odo.value }, marks: fieldState.marks.length }));
    """)
    assert out["untouched"] == {"date": "2026-12-01", "liters": "5", "price": "", "city": "Zvolen", "foreign": False, "odo": "100"}
    assert out["after"] == {"date": "", "liters": "", "price": "", "city": "", "foreign": False, "odo": ""} and out["marks"] == 0


@needs_node
def test_u1_the_feature_switched_off_empties_the_scanned_fields_too():
    out = runc("""
      handler = async () => OK([DRAFT()]); await scanReceipt(file());
      r_odo.value = "777";
      auth.session.features = { scan: false }; syncScanFeature();
      console.log(JSON.stringify({ ...vals(), odo: r_odo.value }));
    """)
    assert out == {"date": "", "liters": "", "price": "", "city": "", "foreign": False, "odo": ""}


@needs_node
def test_u2_loading_a_row_empties_the_odometer_and_list_or_skip_empty_date_and_odometer_and_save_is_off_with_only_the_list():
    out = runc("""
      handler = async () => OK([DRAFT({ page: 1 }), DRAFT({ page: 2 }), DRAFT({ page: 3 })]);
      await scanReceipt(file("application/pdf", 10));
      const buttons = () => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať");
      const res = { listSaveDisabled: r_save.disabled };
      buttons()[0].click(); res.openSaveDisabled = r_save.disabled;
      r_odo.value = "777";
      document.getElementById("scan_back").click();
      res.back = { ...vals(), odo: r_odo.value, saveDisabled: r_save.disabled };
      buttons()[1].click(); res.rowB = { date: r_date.value, odo: r_odo.value };
      r_odo.value = "555"; document.getElementById("scan_skip").click();
      res.skip = { ...vals(), odo: r_odo.value, saveDisabled: r_save.disabled };
      buttons()[2].click(); await createRefuel();
      res.body = saves[0].body;
      console.log(JSON.stringify(res));
    """)
    assert out["listSaveDisabled"] is True and out["openSaveDisabled"] is False
    assert out["back"] == {"date": "", "liters": "", "price": "", "city": "", "foreign": False, "odo": "", "saveDisabled": True}
    assert out["rowB"] == {"date": "2026-12-03", "odo": ""}
    assert out["skip"] == {"date": "", "liters": "", "price": "", "city": "", "foreign": False, "odo": "", "saveDisabled": True}
    assert out["body"]["odometer_km"] is None and out["body"]["liters"] == 41.23


@needs_node
def test_u2_save_comes_back_when_nothing_is_left_open_on_the_list_and_after_a_scan_without_rows():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      scan.rows.forEach(r => { r.state = "skipped"; }); scanShowList(true);
      const allDone = r_save.disabled;
      handler = async () => OK([]); await scanReceipt(file());
      console.log(JSON.stringify({ allDone, noRows: r_save.disabled }));
    """)
    assert out == {"allDone": False, "noRows": False}


@needs_node
def test_u3_while_the_question_is_shown_esc_and_the_close_button_only_dismiss_it_and_only_zavriet_aj_tak_closes():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const confirmShown = () => !document.getElementById("scan_confirm").hidden;
      const res = {};
      modalKeydown({ key: "Escape", preventDefault() {} }); res.first = [activeModalId, confirmShown()];
      modalKeydown({ key: "Escape", preventDefault() {} }); res.esc2 = [activeModalId, confirmShown(), scan.rows.length];
      closeModalById("modal_refuel"); res.third = [activeModalId, confirmShown()];            // the header close button
      closeModalById("modal_refuel"); res.fourth = [activeModalId, confirmShown(), scan.rows.length];
      closeModalById("modal_refuel"); document.getElementById("scan_confirm_leave").click(); res.leave = [activeModalId, scan.rows.length];
      console.log(JSON.stringify(res));
    """)
    assert out["first"] == ["modal_refuel", True] and out["esc2"] == ["modal_refuel", False, 2]
    assert out["third"] == ["modal_refuel", True] and out["fourth"] == ["modal_refuel", False, 2]
    assert out["leave"] == [None, 0]


@needs_node
def test_u4_a_new_scan_with_open_rows_asks_in_the_page_before_it_replaces_them():
    out = runc("""
      let native = 0; globalThis.confirm = () => { native += 1; return true; };
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const res = {};
      handler = async () => OK([DRAFT({ page: 9 })]);
      await scanReceipt(file());
      res.asked = { calls: calls.length, rows: scan.rows.length, text: document.getElementById("scan_confirm").textContent, shown: !document.getElementById("scan_confirm").hidden };
      document.getElementById("scan_replace_keep").click();
      res.kept = { calls: calls.length, rows: scan.rows.length, shown: !document.getElementById("scan_confirm").hidden };
      await scanReceipt(file());
      document.getElementById("scan_replace_yes").click(); await flush(); await flush();
      res.replaced = { calls: calls.length, rows: scan.rows.length, page: scan.rows[0].draft.page };
      scan.rows.forEach(r => { r.state = "saved"; });                       // nothing open: no question
      await scanReceipt(file()); res.noQuestion = calls.length;
      res.native = native;
      console.log(JSON.stringify(res));
    """)
    assert out["asked"]["calls"] == 1 and out["asked"]["rows"] == 2 and out["asked"]["shown"] is True and "Nahradiť" in out["asked"]["text"] and "Ponechať" in out["asked"]["text"]
    assert out["kept"] == {"calls": 1, "rows": 2, "shown": False}
    assert out["replaced"] == {"calls": 2, "rows": 1, "page": 9}
    assert out["noQuestion"] == 3 and out["native"] == 0


@needs_node
def test_u6_413_shows_the_server_text_and_a_large_pdf_is_not_refused_by_the_page():
    out = runq("""
      handler = async () => resp(413, { detail: "Súbor je príliš veľký (najviac 16 MB)." });
      await scanReceipt(file("application/pdf", 12 * 1024 * 1024));
      console.log(JSON.stringify({ calls: calls.length, msg: document.getElementById("scan_msg").textContent }));
    """)
    assert out == {"calls": 1, "msg": "Súbor je príliš veľký (najviac 16 MB)."}


@needs_node
def test_u7_an_empty_type_is_read_by_the_extension_and_any_other_empty_type_stays_refused():
    out = runq("""
      const res = [];
      for (const name of ["a.pdf", "b.JPG", "c.jpeg", "d.png", "e.webp", "f.txt", "g"]) {
        calls.length = 0; handler = async () => OK([]);
        await scanReceipt(file("", 100, name));
        res.push([name, calls.length ? calls[0].cfg.headers["Content-Type"] : document.getElementById("scan_msg").textContent]);
      }
      console.log(JSON.stringify(res));
    """)
    refused = "Podporované sú len fotky JPEG, PNG, WebP a súbory PDF."
    assert out == [["a.pdf", "application/pdf"], ["b.JPG", "image/jpeg"], ["c.jpeg", "image/jpeg"], ["d.png", "image/png"], ["e.webp", "image/webp"], ["f.txt", refused], ["g", refused]]


@needs_node
def test_u8_the_no_plan_line_is_not_a_certainty_and_stays_silent_while_the_plans_are_not_loaded():
    out = run("""
      console.log(JSON.stringify({ none: scanNoPlanWarning("2026-12-03", 1, []), unloaded: scanNoPlanWarning("2026-12-03", 1, undefined), known: scanNoPlanWarning("2026-11-03", 1, allPlansCache) }));
    """)
    assert out == {"none": "", "unloaded": "", "known": "Pre tento mesiac nemáš plán, tankovanie sa možno neuloží."}


@needs_node
def test_u10_a_replaced_scan_never_deletes_the_key_of_the_new_one():
    out = runq("""
      let release1, release2;
      handler = () => new Promise(r => { if (!release1) release1 = r; else release2 = r; });
      const first = scanReceipt(file());
      await flush();
      const second = scanReceipt(file());      // replaces the first (its answer is dropped)
      await flush();
      release1(OK([DRAFT()])); await first; await flush();
      const keys = Array.from(runGuarded.busy);
      const running = scan.running;
      release2(OK([DRAFT({ page: 4 })])); await second;
      console.log(JSON.stringify({ running, keyLive: keys.some(k => k.startsWith("refuelScan")), rows: scan.rows.length, page: scan.rows[0].draft.page }));
    """)
    assert out == {"running": True, "keyLive": True, "rows": 1, "page": 4}


def test_u10_object_urls_are_released_when_the_session_ends_and_when_the_page_reloads_for_another_account():
    sign_out = extract_function(SCRIPT, "signOut")
    enter = extract_function(SCRIPT, "enterApp")
    assert "scanReset" in sign_out
    assert enter.index("scanReset") < enter.index("location.reload")


@needs_node
def test_u11_an_impossible_calendar_date_is_treated_as_not_found_with_a_fixed_note():
    out = runc("""
      const bad = DRAFT({ fields: { ...DRAFT().fields, refuel_date: "2026-02-31" } });
      handler = async () => OK([bad]); await scanReceipt(file());
      console.log(JSON.stringify({ v: vals(), date: noteOf("r_date"), reasons: scan.rows[0].draft.reasons, mark: scan.rows[0].draft.marks.date, notes: document.getElementById("scan_notes").textContent }));
    """, names=["u431Valid"])
    assert out["v"]["date"] == "" and out["mark"] == "check"
    assert out["reasons"]["date"] == "Dátum z bločku nie je platný dátum."
    assert out["date"]["text"] == "z bločku – skontroluj" and out["date"]["title"] == "Dátum z bločku nie je platný dátum." and "scan-check" in out["date"]["input"]
    assert out["notes"] == ""   # 0.9.2: the sentence is the title of the amber line and of the note, not a visible bullet


@needs_node
def test_u13_the_single_row_path_settles_the_foreign_tick_like_the_list_path():
    out = runc("""
      const fr = DRAFT({ fields: { ...DRAFT().fields, is_foreign: true } });
      handler = async () => OK([fr]); await scanReceipt(file());
      const first = { tick: r_foreign.checked, base: scan.foreignBase };
      handler = async () => OK([DRAFT()]); await rescan(file());      // the scan's own tick does not travel to the next single row
      console.log(JSON.stringify({ first, second: { tick: r_foreign.checked, base: scan.foreignBase } }));
    """)
    assert out["first"] == {"tick": True, "base": False}
    assert out["second"] == {"tick": False, "base": False}


# ------------------------------------------------------------------ page round 2 (PG1 to PG6, after the real-browser run)

@needs_node
def test_pg1_the_foreign_tick_of_a_row_comes_from_that_row_only_never_from_a_click_on_the_previous_one():
    out = runc("""
      const fr = DRAFT({ fields: { ...DRAFT().fields, is_foreign: true }, marks: { ...DRAFT().marks, country: "check" }, reasons: { country: "Vytlačená krajina nie je SK." } });
      handler = async () => OK([DRAFT({ page: 1 }), fr, DRAFT({ page: 3 }), DRAFT({ page: 4 })]);
      await scanReceipt(file("application/pdf", 10));
      const open = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i].click();
      const back = () => scanShowList(false);
      const res = {};
      open(0); res.a = r_foreign.checked;
      r_foreign.checked = true;                               // a stray click on the tick of row A
      back(); r_foreign.checked = true;                       // and one while only the list is shown
      open(1); res.b = [r_foreign.checked, !!noteOf("r_foreign")];
      back(); open(2); res.c = [r_foreign.checked, !!noteOf("r_foreign")];
      r_foreign.checked = true; back(); open(3); res.d = r_foreign.checked;
      console.log(JSON.stringify(res));
    """)
    assert out == {"a": False, "b": [True, True], "c": [False, False], "d": False}


@needs_node
def test_pg1_with_only_the_list_shown_the_form_is_inert_and_after_a_save_it_is_inert_at_once():
    out = runc("""
      handler = async () => OK([DRAFT({ page: 1 }), DRAFT({ page: 2 })]);
      await scanReceipt(file("application/pdf", 10));
      const fields = () => document.getElementById("scan_fields");
      const res = { list: fields().inert === true };
      document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[0].click();
      res.open = fields().inert === true;
      await createRefuel();
      res.afterSave = fields().inert === true;
      scan.rows.forEach(r => { r.state = "skipped"; }); scanShowList(true);
      res.nothingOpen = fields().inert === true;
      console.log(JSON.stringify(res));
    """)
    assert out == {"list": True, "open": False, "afterSave": True, "nothingOpen": False}


@needs_node
def test_pg4_what_the_user_typed_in_the_odometer_before_the_first_row_stays_and_a_later_row_never_inherits_it():
    out = runc("""
      r_odo.value = "55000";
      handler = async () => OK([DRAFT()]); await scanReceipt(file());                 // one receipt: opens at once
      const single = r_odo.value;
      r_odo.value = "55100"; handler = async () => OK([DRAFT({ page: 2 })]); await rescan(file());   // a replaced row: the odometer belonged to the old one
      const replaced = r_odo.value;
      scanReset(); r_odo.value = "60000";
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const btn = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i];
      const list = r_odo.value; btn(0).click(); const first = r_odo.value;
      scanShowList(true); btn(1).click();
      console.log(JSON.stringify({ single, replaced, list, first, second: r_odo.value }));
    """)
    assert out == {"single": "55000", "replaced": "", "list": "60000", "first": "60000", "second": ""}


@needs_node
def test_pg6a_slovak_counts_and_no_stale_remaining_message_after_the_last_skip():
    out = runc("""
      const drafts = n => Array.from({ length: n }, (_, i) => DRAFT({ page: i + 1 }));
      const res = [];
      for (const n of [2, 3, 6]) {
        scan.rows.forEach(r => { r.state = "skipped"; });
        handler = async () => OK(drafts(n)); await rescan(file("application/pdf", 10));
        document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[0].click();
        await createRefuel(); res.push(document.getElementById("scan_msg").textContent);
      }
      scan.rows.forEach(r => { r.state = "skipped"; });                              // one row is left: skip it
      scan.rows[2].state = ""; scanShowList(true); scanOpenRow(2);
      scanShowMessage("Tankovanie bolo uložené. Zostáva 1 bloček.", false);
      document.getElementById("scan_skip").click();
      res.push(document.getElementById("scan_msg").textContent);
      console.log(JSON.stringify(res));
    """)
    # page round 4 (PG8-8b): "Tankovanie bolo uložené." is said once, by the page banner; the scan line carries only the count
    assert out[0] == "Zostáva 1 bloček."
    assert out[1] == "Zostávajú 2 bločky." and out[2] == "Zostáva 5 bločkov."
    assert out[3] == ""


@needs_node
def test_pg6b_the_expired_login_message_goes_after_a_successful_login():
    out = runc("""
      handler = async () => resp(401, { detail: "x" });
      await scanReceipt(file());
      const before = document.getElementById("scan_msg").textContent;
      scanClearLoginMessage();
      const after = document.getElementById("scan_msg").textContent;
      scanShowMessage("Iná správa", true); scanClearLoginMessage();
      console.log(JSON.stringify({ before, after, other: document.getElementById("scan_msg").textContent }));
    """)
    assert out["before"].startswith("Prihlásenie vypršalo") and out["after"] == "" and out["other"] == "Iná správa"
    assert "scanClearLoginMessage" in extract_function(SCRIPT, "enterApp")


@needs_node
def test_pg6c_the_busy_message_turns_neutral_when_the_countdown_ends_and_a_503_shows_the_server_text_once():
    out = runq("""
      handler = async () => resp(429, { detail: "x", busy: true, retry_after: 2 }, { "Retry-After": "2" });
      await scanReceipt(file());
      const during = { text: document.getElementById("scan_msg").textContent, error: document.getElementById("scan_msg").classList.contains("error") };
      tick(); tick();
      const after = { text: document.getElementById("scan_msg").textContent, error: document.getElementById("scan_msg").classList.contains("error"), disabled: document.getElementById("scan_btn").disabled };
      handler = async () => resp(503, { detail: "Služba čítania bločkov je preťažená, skús to neskôr." }, { "Retry-After": "5" });
      await scanReceipt(file());
      console.log(JSON.stringify({ during, after, s503: document.getElementById("scan_msg").textContent, wait: document.getElementById("scan_wait").textContent }));
    """)
    assert out["during"]["error"] is True and out["after"] == {"text": "Môžeš skúsiť znova.", "error": False, "disabled": False}
    assert out["s503"] == "Služba čítania bločkov je preťažená, skús to neskôr." and out["wait"] == "5 s"


@needs_node
def test_pg6d_an_unsupported_file_is_refused_before_the_replace_question():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      calls.length = 0;
      await scanReceipt(file("image/heic", 100, "a.heic"));
      console.log(JSON.stringify({ asked: !document.getElementById("scan_confirm").hidden, msg: document.getElementById("scan_msg").textContent, calls: calls.length, rows: scan.rows.length }));
    """)
    assert out == {"asked": False, "msg": "Podporované sú len fotky JPEG, PNG, WebP a súbory PDF.", "calls": 0, "rows": 2}


@needs_node
def test_pg6f_the_disabled_save_has_a_visible_hint_while_only_the_list_is_shown():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const hint = () => document.getElementById("scan_save_hint");
      const res = { list: [hint().hidden, hint().textContent] };
      document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[0].click();
      res.open = hint().hidden;
      console.log(JSON.stringify(res));
    """)
    assert out == {"list": [False, "Najprv vyber bloček zo zoznamu."], "open": True}


@needs_node
def test_pg6g_the_open_plan_button_sits_in_the_visible_message_line_of_the_dialog():
    out = run_node("""
const guideCtx = { planId: 5 };
const allPlansCache = [{ id: 5, vehicle_id: 1, year: 2026, month: 12 }, { id: 6, vehicle_id: 1, year: 2026, month: 11 }];
let activeModalId = "modal_refuel";
const mk = () => ({ kids: [], appendChild(n) { this.kids.push(n); } });
const lines = { modal_refuel_msg: mk() }; const action_status = mk();
const document = { getElementById: id => lines[id] || null, createElement() { return { set className(v) {}, set textContent(v) {}, set type(v) {} }; }, createTextNode() { return {}; } };
function announce() {} function openPlanInMonth() {}
""", ["refuelPlanNotice", "announceRefuelElsewhere"], """
      announceRefuelElsewhere({ month_plan_id: 6 });
      const open = { dialog: lines.modal_refuel_msg.kids.length, hidden: action_status.kids.length };
      activeModalId = null;
      announceRefuelElsewhere({ month_plan_id: 6 });
      console.log(JSON.stringify({ open, closed: { dialog: lines.modal_refuel_msg.kids.length, status: action_status.kids.length } }));
    """)
    assert out == {"open": {"dialog": 2, "hidden": 0}, "closed": {"dialog": 2, "status": 2}}


# ------------------------------------------------------------------ page round 3 (PG7)

@needs_node
def test_pg7_1_the_form_is_live_again_after_every_way_out_of_the_list_state():
    out = runc("""
      const two = () => { handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); return rescan(file("application/pdf", 10)); };
      const st = () => ({ inert: document.getElementById("scan_fields").inert === true, hintHidden: document.getElementById("scan_save_hint").hidden, saveOff: document.getElementById("r_save").disabled });
      const res = {};
      await two(); res.list = st();
      closeModalById("modal_refuel"); document.getElementById("scan_confirm_leave").click();      // "Zavrieť aj tak"
      res.closed = st();
      await two(); scanReset(); res.reset = st();                                                  // logout / another session
      await two(); scan.force = true; closeModalById("modal_refuel"); res.forced = st();
      await two(); handler = async () => OK([]); await rescan(file("application/pdf", 10)); res.emptyAnswer = st();   // a second scan that finds nothing replaces the list
      await two(); auth.session.features = { scan: false }; syncScanFeature(); res.off = { inert: document.getElementById("scan_fields") ? document.getElementById("scan_fields").inert === true : false, ui: !!scan.ui };
      console.log(JSON.stringify(res));
    """)
    assert out["list"] == {"inert": True, "hintHidden": False, "saveOff": True}
    live = {"inert": False, "hintHidden": True, "saveOff": False}
    assert out["closed"] == live and out["reset"] == live and out["forced"] == live and out["emptyAnswer"] == live
    assert out["off"] == {"inert": False, "ui": False}


# ------------------------------------------------------------------ page round 4 (PG8)

@needs_node
def test_pg8_4_with_only_the_list_shown_there_is_no_save_button_and_the_hint_is_on_top_of_the_list():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const save = document.getElementById("r_save"), hint = document.getElementById("scan_save_hint"), list = document.getElementById("scan_list");
      const res = { list: [save.hidden, save.disabled, hint.hidden, hint.parentElement.id, hint.parentElement.children.indexOf(list) === hint.parentElement.children.indexOf(hint) + 1] };
      document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[0].click();
      res.row = [save.hidden, save.disabled, hint.hidden];
      scan.rows.forEach(r => { r.state = "skipped"; }); scanShowList(true);
      res.none = [save.hidden, save.disabled, hint.hidden];
      scan.rows.forEach(r => { r.state = ""; }); scanShowList(true); scan.running = true; scanSyncSave(); scan.running = false;
      res.running = [save.hidden, save.disabled];
      console.log(JSON.stringify(res));
    """)
    assert out == {"list": [True, True, False, "scan_box", True], "row": [False, False, True], "none": [False, False, True], "running": [False, True]}


@needs_node
def test_pg8_6_a_foreign_tick_set_by_hand_before_the_scan_does_not_come_back_after_a_save():
    out = runc("""
      const res = {};
      r_foreign.checked = true; handler = async () => OK([DRAFT()]); await scanReceipt(file());
      await createRefuel(); res.single = [r_foreign.checked, activeModalId];
      activeModalId = "modal_refuel"; r_foreign.checked = true;
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const open = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i].click();
      open(0); await createRefuel(); res.afterFirst = [r_foreign.checked, scan.rows.map(r => r.state)];
      open(1); r_foreign.checked = true; await createRefuel(); res.afterSecond = [r_foreign.checked, activeModalId, scan.rows.map(r => r.state)];
      console.log(JSON.stringify(res));
    """)
    assert out == {"single": [False, None], "afterFirst": [False, ["saved", ""]], "afterSecond": [False, None, []]}   # after the last row the dialog closes and the scan is reset


@needs_node
def test_pg8_7_an_odometer_typed_with_no_row_loaded_survives_the_next_scan():
    out = runc("""
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const open = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i].click();
      open(0); document.getElementById("scan_skip").click(); open(0); document.getElementById("scan_skip").click();   // everything skipped, the form is empty and live
      r_odo.value = "555";
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      open(0); const first = r_odo.value;
      r_odo.value = "777"; scanShowList(true); open(1);                                  // a value typed on a loaded row goes with that row
      console.log(JSON.stringify({ first, second: r_odo.value }));
    """)
    assert out == {"first": "555", "second": ""}


@needs_node
def test_pg8_8_the_red_lines_go_when_their_cause_is_gone_and_a_save_says_it_once():
    out = runc("""
      const line = () => document.getElementById("modal_refuel_msg");
      const red = t => { line().textContent = t; line().classList.add("error"); };
      const txt = () => line().textContent;
      const res = {};
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const open = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i].click();
      red("Vyber dátum tankovania."); open(0); res.open = txt();
      red("x"); document.getElementById("scan_skip").click(); res.skip = txt();
      red("x"); open(0); red("x"); document.getElementById("scan_back").click(); res.back = txt();
      red("x"); scanShowMessage("Súbor je prázdny.", true); await scanReceipt(file("application/pdf", 10)); res.newFileLine = [txt(), document.getElementById("scan_msg").textContent];
      scanShowMessage("Súbor je prázdny.", true); scanAskReplace(file()); res.question = [txt(), document.getElementById("scan_msg").textContent];
      scanShowMessage("Súbor je prázdny.", true); scanDismissQuestion(); res.answered = document.getElementById("scan_msg").textContent;
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await rescan(file("application/pdf", 10));
      open(1); markFieldError("r_date", "Vyber dátum tankovania."); red("Vyber dátum tankovania."); onFieldEdited({ target: r_date }); res.edited = [txt(), !!noteOf("r_date")];
      red("x"); res.keptWhenNotAboutTheField = (onFieldEdited({ target: r_city }), txt());
      await createRefuel(); res.afterSave = [txt(), document.getElementById("scan_msg").textContent];
      console.log(JSON.stringify(res));
    """, names=["markFieldError"])
    assert out["open"] == "" and out["skip"] == "" and out["back"] == "" and out["newFileLine"] == ["", ""]
    assert out["question"] == ["", ""] and out["answered"] == "" and out["edited"][0] == "" and out["keptWhenNotAboutTheField"] == "x"
    assert out["afterSave"] == ["", "Zostáva 1 bloček."]


# ------------------------------------------------------------------ page round 5 (PG9)

@needs_node
def test_pg9_5_a_server_refusal_line_stays_when_unrelated_things_happen_and_goes_with_its_field_the_next_save_or_the_close():
    out = runc("""
      const line = () => document.getElementById("modal_refuel_msg");
      const red = origin => { line().textContent = "Mesačný plán sa nenašiel."; line().classList.add("error"); if (origin) line().setAttribute("data-origin", origin); else line().removeAttribute("data-origin"); };
      const txt = () => line().textContent;
      const res = {};
      handler = async () => OK([DRAFT(), DRAFT({ page: 2 })]); await scanReceipt(file("application/pdf", 10));
      const open = i => document.getElementById("scan_list").byTag("button").filter(b => b.textContent === "Skontrolovať")[i].click();
      for (const origin of ["server", "field", ""]) {
        const r = {};
        red(origin); await scanReceipt(file("text/plain", 5, "notes.txt")); r.refusedFile = txt();
        red(origin); scanAskReplace(file()); r.question = txt();
        red(origin); scanDismissQuestion(); r.answered = txt();
        red(origin); open(0); r.open = txt();
        red(origin); document.getElementById("scan_skip").click(); r.skip = txt();
        res[origin || "plain"] = r;
      }
      red("server"); markFieldError("r_liters", "Litre musia byť väčšie ako 0."); onFieldEdited({ target: r_liters }); res.fieldEdited = txt();
      red("server"); open(1); res.edit_other = txt();
      console.log(JSON.stringify(res));
    """, names=["markFieldError"])
    # 0.9.1 (deliberate change): the line of the server now also goes when another row is opened and when the list is shown (skip leads to the list)
    kept = {"refusedFile": "Mesačný plán sa nenašiel.", "question": "Mesačný plán sa nenašiel.", "answered": "Mesačný plán sa nenašiel."}
    gone_with_row = {"open": "", "skip": ""}
    gone = {k: "" for k in [*kept, *gone_with_row]}
    assert out["server"] == {**kept, **gone_with_row} and out["field"] == gone and out["plain"] == gone
    assert out["fieldEdited"] == "" and out["edit_other"] == ""


@needs_node
def test_pg9_5_the_next_save_attempt_clears_the_old_server_refusal():
    out = runc("""
      handler = async () => OK([DRAFT()]); await scanReceipt(file());
      const line = document.getElementById("modal_refuel_msg");
      line.textContent = "Mesačný plán sa nenašiel."; line.classList.add("error"); line.setAttribute("data-origin", "server");
      await createRefuel();
      console.log(JSON.stringify({ text: line.textContent, saves: saves.length }));
    """)
    assert out == {"text": "", "saves": 1}


@needs_node
def test_pg9_6_a_warning_that_only_repeats_its_reason_is_not_said_twice():
    out = runc("""
      const d = DRAFT({ marks: { ...DRAFT().marks, liters: "check" }, reasons: { liters: "Na bločku nie je vidieť jednotku litre." },
        warnings: [{ code: "unit_not_printed", text: "Na bločku nie je vidieť jednotku litre, skontroluj množstvo." }, { code: "other", text: "Iné upozornenie." }] });
      handler = async () => OK([d]); await scanReceipt(file());
      console.log(JSON.stringify([...document.getElementById("scan_notes").children].map(li => li.textContent).filter(Boolean)));
    """)
    assert out == []   # 0.9.2: closed by default; the sentences (still de-duplicated) are in the title and appear on a click
    out = runc("""
      const d = DRAFT({ marks: { ...DRAFT().marks, liters: "check" }, reasons: { liters: "Na bločku nie je vidieť jednotku litre." },
        warnings: [{ code: "unit_not_printed", text: "Na bločku nie je vidieť jednotku litre, skontroluj množstvo." }, { code: "other", text: "Iné upozornenie." }] });
      handler = async () => OK([d]); await scanReceipt(file());
      const line = draftEl().byClass("scan-compare")[0];
      const title = line.getAttribute("title"); line.click();
      console.log(JSON.stringify({ title, open: line.getAttribute("aria-expanded"), items: [...document.getElementById("scan_notes").children].map(li => li.textContent).filter(Boolean) }));
    """)
    assert out["title"] == "Na bločku nie je vidieť jednotku litre.\nIné upozornenie." and out["open"] == "true"
    assert out["items"] == ["Na bločku nie je vidieť jednotku litre.", "Iné upozornenie."]


def test_pg9_1_2_3_source_checks_the_guard_covers_the_whole_card_every_scan_focus_keeps_the_scroll_and_the_top_padding_follows_the_line():
    start = SCRIPT.index("// ===== Receipt scan (0.9.0) =====")
    end = SCRIPT.index("\n      }\n", SCRIPT.index("function scanCloseGuard"))
    region = SCRIPT[start:end]
    assert len(region.splitlines()) > 500 and region.count(".focus()") == 0
    assert ".modal-card.scan-settling > * { pointer-events: none; }" in HTML and "ui.card.classList.add(\"scan-settling\")" in SCRIPT
    assert "scrollPaddingTop" in SCRIPT and "ResizeObserver" in SCRIPT
