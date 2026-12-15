"""0.9.0 integration: the scan and the calendar in the new-refuel dialog, the REAL page in headless Chromium (own temporary profile, nothing visible)
against the stdlib fake server of test_ui_integrate090_server.py. Needs U431_CHROMIUM and U431_PLAYWRIGHT (as test_ui_datepicker_dom.py), otherwise skipped.
Cases: a (scan sets the date, the visible field shows it), b (marks on the visible field), c (Esc order, Tab order), d (layout and stacking),
e (edit form calendar, scan switched off), f (typed date then scan)."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from test_ui_integrate090_server import FakeServer, receipt_png
from ui_helpers import NODE

CHROMIUM = os.environ.get("U431_CHROMIUM", "")
PLAYWRIGHT = os.environ.get("U431_PLAYWRIGHT", "")
needs_browser = pytest.mark.skipif(not (NODE and CHROMIUM and PLAYWRIGHT and Path(CHROMIUM).exists() and Path(PLAYWRIGHT).exists()), reason="U431_CHROMIUM / U431_PLAYWRIGHT not set (headless Chromium + playwright-core)")

RUNNER = r"""
const { chromium } = require(process.env.PW);
const fs = require('fs');
const URL_ = process.env.URL_;
const COMBOS = JSON.parse(process.env.COMBOS || '[[1440,"light"]]');
const SHOTS = process.env.SHOTS || '';
const PNG = fs.readFileSync(process.env.RECEIPT);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ctl = async q => (await fetch(URL_ + '/__ctl?' + q)).json();

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM, headless: true });
  const results = {};
  for (const [width, theme] of COMBOS) {
    const key = theme + '-' + width;
    const out = (results[key] = {});
    const errors = [];
    async function open(scanOn = true) {
      await ctl('scan=' + (scanOn ? 'on' : 'off') + '&scenario=one');
      const ctx = await browser.newContext({ viewport: { width, height: width < 600 ? 800 : 900 } });
      const page = await ctx.newPage();
      page.on('pageerror', e => errors.push(String(e)));
      await page.goto(URL_ + '/ui');
      await page.waitForFunction(() => typeof guideCtx !== 'undefined' && guideCtx.planId !== null, null, { timeout: 15000 });
      await page.evaluate(t => document.body.setAttribute('data-theme', t), theme);
      page._ctx = ctx;
      return page;
    }
    const shot = async (page, name) => { if (SHOTS) { await page.evaluate(() => { const pop = document.querySelector('.u431-pop'); const w = document.getElementById('r_date') && document.getElementById('r_date').previousElementSibling; const m = document.getElementById('modal_refuel'); if (w && m && m.classList.contains('open') && !(pop && !pop.hidden) && getComputedStyle(w).display !== 'none') w.scrollIntoView({ block: 'center' }); }).catch(() => {}); await sleep(120); } if (SHOTS) await page.screenshot({ path: SHOTS + '/' + key + '-' + name + '.png' }); };
    const openDialog = async page => { await page.evaluate(() => openAddRefuel()); await sleep(80); };
    const scanOf = async (page, scenario) => {
      await ctl('scenario=' + scenario);
      const before = (await ctl('x=1')).scan_calls;
      await page.setInputFiles('#scan_file', { name: 'r.png', mimeType: 'image/png', buffer: PNG });
      await sleep(200);
      // a scan with unsaved rows asks first (round 1, U4): the person presses "Nahradiť"
      await page.evaluate(() => { const y = document.getElementById('scan_replace_yes'); if (y && !document.getElementById('scan_confirm').hidden) y.click(); });
      for (let i = 0; i < 60 && (await ctl('x=1')).scan_calls <= before; i++) await sleep(100);
      await page.waitForFunction(() => !!document.getElementById('scan_summary') || !!document.getElementById('scan_readout'), null, { timeout: 15000 });
      await sleep(350);
    };
    const vis = id => `document.getElementById('${id}').previousElementSibling.querySelector('.u431-text')`;
    const visText = (page, id) => page.evaluate(`${vis(id)}.value`);
    const real = (page, id) => page.evaluate(i => document.getElementById(i).value, id);
    const rowButton = async (page, n) => { await page.evaluate(i => document.querySelectorAll('#scan_table tbody button')[i].click(), n); await sleep(120); };
    const backToList = async page => { await page.evaluate(() => document.getElementById('scan_back').click()); await sleep(100); };
    const popOpen = page => page.evaluate(() => { const p = document.querySelector('.u431-pop'); return !!p && !p.hidden; });
    const dialogOpen = page => page.evaluate(() => document.getElementById('modal_refuel').classList.contains('open'));
    const markInfo = (page, id) => page.evaluate(`(() => { const t = ${vis(id)} || document.getElementById('${id}'); const cs = getComputedStyle(t); return { cls: t.className, note: (document.getElementById('fe_${id}') || {}).textContent || null, shadow: cs.boxShadow, borderStyle: cs.borderTopStyle, borderColor: cs.borderTopColor, describedBy: t.getAttribute('aria-describedby') || '' }; })()`);

    // ---- a: the scan sets the date, the visible field shows it ----
    let p = await open();
    await openDialog(p);
    out.dialogOpens = await dialogOpen(p);
    await scanOf(p, 'one');
    out.a_one_real = await real(p, 'r_date');
    out.a_one_text = await visText(p, 'r_date');
    out.a_one_noteDate = await p.evaluate(() => (document.getElementById('fe_r_date') || {}).textContent || null);
    await shot(p, 'a-one-loaded');
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    out.a_seven_first_text = await visText(p, 'r_date');
    out.a_seven_first_real = await real(p, 'r_date');
    await backToList(p);
    await rowButton(p, 3);                       // the row whose date the scan could not read
    out.a_missing_text = await visText(p, 'r_date');
    out.a_missing_real = await real(p, 'r_date');
    out.a_missing_note = await p.evaluate(() => (document.getElementById('fe_r_date') || {}).textContent || null);
    await shot(p, 'a-date-missing');
    await backToList(p);
    await rowButton(p, 1);
    out.a_switch_text = await visText(p, 'r_date');
    out.a_switch_real = await real(p, 'r_date');
    await backToList(p);
    await rowButton(p, 3);
    out.a_missing_again_text = await visText(p, 'r_date');
    await p._ctx.close();

    // ---- b: marks on the visible field ----
    p = await open();
    await openDialog(p);
    await scanOf(p, 'marks');
    await rowButton(p, 0);                       // date: check
    out.b_check = await markInfo(p, 'r_date');
    out.b_check_liters = await markInfo(p, 'r_liters');
    out.b_plain = await markInfo(p, 'r_odo');
    await shot(p, 'b-check');
    await backToList(p);
    await rowButton(p, 1);                       // date: missing
    out.b_missing = await markInfo(p, 'r_date');
    await shot(p, 'b-missing');
    await backToList(p);
    await rowButton(p, 2);                       // date: ok
    out.b_ok = await markInfo(p, 'r_date');
    await shot(p, 'b-ok');
    // typing removes the mark (the first key, before any commit)
    await p.focus('#r_date_nothing').catch(() => {});
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press('End');
    await p.keyboard.type('1');
    out.b_after_typing = await markInfo(p, 'r_date');
    await p.keyboard.press('Tab');
    out.b_after_typing_blur = await markInfo(p, 'r_date');
    // a pick from the calendar removes the mark (row with a "missing" date)
    await backToList(p);
    await rowButton(p, 1);
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press('ArrowDown');
    await sleep(120);
    await p.evaluate(() => document.querySelector('.u431-pop button.u431-d:not([disabled])').click());
    await sleep(500);
    out.b_after_pick = await markInfo(p, 'r_date');
    out.b_after_pick_real = await real(p, 'r_date');
    // a typed unreadable entry on a "missing" date also removes the amber mark (the person answered the field)
    await backToList(p);
    await rowButton(p, 1);
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.type('abc');
    out.b_after_bad_typing = await markInfo(p, 'r_date');
    await p._ctx.close();

    // ---- c: Esc order and Tab order ----
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press('ArrowDown');
    await sleep(120);
    out.c_calendar_open = await popOpen(p);
    await p.keyboard.press('Escape');
    await sleep(120);
    out.c_esc1_pop = await popOpen(p);
    out.c_esc1_dialog = await dialogOpen(p);
    out.c_esc1_confirm = await p.evaluate(() => !document.getElementById('scan_confirm').hidden);
    out.c_esc1_focus = await p.evaluate(() => document.activeElement.className);
    await p.keyboard.press('Escape');
    await sleep(120);
    out.c_esc2_dialog = await dialogOpen(p);
    out.c_esc2_confirm = await p.evaluate(() => !document.getElementById('scan_confirm').hidden);
    await shot(p, 'c-confirm');
    await p.keyboard.press('Escape');
    await sleep(120);
    out.c_esc3_dialog = await dialogOpen(p);
    await p._ctx.close();

    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    const tabs = async n => {
      const seen = [];
      for (let i = 0; i < n; i++) {
        await p.keyboard.press('Tab');
        seen.push(await p.evaluate(() => { const a = document.activeElement; if (a.id) return '#' + a.id; if (a.classList.contains('u431-text')) return 'text:' + a.closest('.u431-field').nextElementSibling.id; if (a.classList.contains('u431-open')) return 'cal:' + a.closest('.u431-field').nextElementSibling.id; if (a.classList.contains('scan-thumb')) return 'thumb'; return a.tagName + '.' + a.className; }));
      }
      return seen;
    };
    await p.evaluate(() => document.getElementById('scan_btn').focus());
    out.c_tabs_list = await tabs(22);
    await rowButton(p, 0);
    await p.evaluate(() => document.getElementById('scan_btn').focus());
    out.c_tabs_row = await tabs(26);
    await p._ctx.close();

    // ---- d: layout and stacking ----
    p = await open();
    await openDialog(p);
    await scanOf(p, 'one');
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press('ArrowDown');
    await sleep(200);
    const layout = () => p.evaluate(() => {
      const pop = document.querySelector('.u431-pop');
      const r = pop.getBoundingClientRect();
      const pts = [[r.left + 6, r.top + 6], [r.right - 6, r.top + 6], [r.left + 6, r.bottom - 6], [r.right - 6, r.bottom - 6], [(r.left + r.right) / 2, (r.top + r.bottom) / 2]];
      const onTop = pts.map(([x, y]) => { const e = document.elementFromPoint(x, y); return !!(e && e.closest('.u431-pop')); });
      const card = document.querySelector('#modal_refuel .modal-card').getBoundingClientRect();
      return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, vw: innerWidth, vh: innerHeight, onTop, z: getComputedStyle(pop).zIndex, modalZ: getComputedStyle(document.getElementById('modal_refuel')).zIndex,
        hscroll: document.documentElement.scrollWidth > innerWidth, cardLeft: card.left, cardRight: card.right, thumb: !!document.querySelector('.scan-thumb') };
    });
    out.d_layout = await layout();
    await shot(p, 'd-calendar-open');
    await p.keyboard.press('Escape');
    await sleep(100);
    // the zoomed receipt closes an open calendar
    await p.keyboard.press('ArrowDown');
    await sleep(150);
    out.d_open_before_zoom = await popOpen(p);
    await p.evaluate(() => document.querySelector('.scan-thumb').click());
    await sleep(150);
    out.d_after_zoom_click = await popOpen(p);
    await shot(p, 'd-zoomed-receipt');
    // with the receipt zoomed, the calendar still sits on top of it
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press('ArrowDown');
    await sleep(200);
    out.d_layout_zoomed = await layout();
    await shot(p, 'd-calendar-over-zoomed');
    await p._ctx.close();

    // ---- e: the edit form keeps its calendar; the scan switched off leaves the 0.8.0 dialog ----
    p = await open();
    await p.evaluate(async () => { list_mid_refuels.value = '7'; await loadRefuelsByMonth(); await editRefuel(1); });
    await sleep(250);
    out.e_edit_has_calendar = await p.evaluate(() => !!document.querySelector('#edit_modal .u431-field .u431-text'));
    out.e_edit_text = await p.evaluate(() => { const t = document.querySelector('#edit_modal .u431-text'); return t ? t.value : null; });
    await shot(p, 'e-edit-refuel');
    await p._ctx.close();
    p = await open(false);
    await openDialog(p);
    out.e_off_scan_elements = await p.evaluate(() => document.querySelectorAll('#scan_btn, #scan_cols, #scan_box, #scan_file, .scan-box').length);
    out.e_off_calendar = await p.evaluate(() => !!document.querySelector('#modal_refuel .u431-field .u431-text'));
    out.e_off_children = await p.evaluate(() => Array.from(document.querySelector('#modal_refuel .modal-card').children).map(c => c.id || c.tagName));
    out.e_off_text = await visText(p, 'r_date');
    await shot(p, 'e-scan-off');
    await p._ctx.close();

    // ---- f: typed date then scan; unreadable entry then scan ----
    p = await open();
    await openDialog(p);
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.type('5.12.2026');
    await p.keyboard.press('Tab');
    out.f_typed_real = await real(p, 'r_date');
    await scanOf(p, 'one');
    out.f_after_scan_real = await real(p, 'r_date');
    out.f_after_scan_text = await visText(p, 'r_date');
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press('Control+A');
    await p.keyboard.type('abc');
    await p.keyboard.press('Tab');
    out.f_bad_hint_shown = await p.evaluate(() => { const h = document.querySelector('#r_date').previousElementSibling.querySelector('.u431-hint'); return h ? !h.hidden && h.textContent : null; });
    out.f_bad_invalid = await p.evaluate(`${vis('r_date')}.getAttribute('aria-invalid')`);
    await shot(p, 'f-invalid-typed');
    await scanOf(p, 'one');
    out.f_hint_after_scan = await p.evaluate(() => { const h = document.querySelector('#r_date').previousElementSibling.querySelector('.u431-hint'); return h ? !h.hidden && h.textContent : null; });
    out.f_invalid_after_scan = await p.evaluate(`${vis('r_date')}.getAttribute('aria-invalid')`);
    out.f_text_after_scan = await visText(p, 'r_date');
    await shot(p, 'f-after-scan');
    await p._ctx.close();

    // ---- round 1 (U1 to U4, U9, U11, U12) ----
    const closeBtn = page => page.evaluate(() => document.querySelector('#modal_refuel .modal-head button').click());
    const formState = page => page.evaluate(`(() => ({ date: ${vis('r_date')}.value, real: r_date.value, liters: r_liters.value, price: r_price.value, city: r_city.value, odo: r_odo.value, foreign: r_foreign.checked }))()`);
    const confirmShown = page => page.evaluate(() => !document.getElementById('scan_confirm').hidden);
    const savedBodies = async () => (await ctl('x=1')).saved_bodies;

    try {
    // U1: close with confirmation, reopen: all empty; the dialog where no scan row was loaded keeps its values
    p = await open();
    await openDialog(p);
    await scanOf(p, 'one');
    await p.fill('#r_odo', '123456');
    await p.evaluate(() => { r_foreign.checked = true; });
    await closeBtn(p); await sleep(100);
    out.u1_asked = await confirmShown(p);
    await p.evaluate(() => document.getElementById('scan_confirm_leave').click()); await sleep(150);
    out.u1_closed = !(await dialogOpen(p));
    await openDialog(p);
    out.u1_reopened = await formState(p);
    await shot(p, 'u1-reopened-empty');
    await p._ctx.close();
    p = await open();
    await openDialog(p);
    await p.fill('#r_liters', '5'); await p.fill('#r_city', 'Zvolen');
    await p.keyboard.press('Escape'); await sleep(100);
    out.u1_plain_closed = !(await dialogOpen(p));
    await openDialog(p);
    out.u1_plain_kept = await formState(p);
    await p._ctx.close();
    p = await open();                                   // the feature goes off under a loaded row
    await openDialog(p);
    await scanOf(p, 'one');
    await p.fill('#r_odo', '999');
    await p.evaluate(() => { auth.session.features = { scan: false }; syncScanFeature(); }); await sleep(100);
    out.u1_off = await formState(p);
    await p._ctx.close();
    } catch (e) { out.err_U1 = String(e).slice(0, 300); try { await p._ctx.close(); } catch (_) {} }
    try {
    // U2: odometer typed on row A never reaches row B; list/skip empty the form; save is off with only the list; the POST body proves it
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    out.u2_list_save_disabled = await p.evaluate(() => document.getElementById('r_save').disabled);
    await rowButton(p, 0);
    out.u2_row_save_disabled = await p.evaluate(() => document.getElementById('r_save').disabled);
    await p.fill('#r_odo', '777');
    await backToList(p);
    out.u2_back = await formState(p);
    out.u2_back_save_disabled = await p.evaluate(() => document.getElementById('r_save').disabled);
    await shot(p, 'u2-list-save-off');
    await rowButton(p, 1);
    out.u2_rowB_odo = await p.evaluate(() => r_odo.value);
    await p.fill('#r_odo', '555');
    await p.evaluate(() => document.getElementById('scan_skip').click()); await sleep(100);
    out.u2_skip = await formState(p);
    await rowButton(p, 2);
    await p.evaluate(() => document.getElementById('r_save').click());
    await p.waitForFunction(() => /uložen/i.test(document.getElementById('scan_msg').textContent), null, { timeout: 8000 }).catch(() => {});
    await sleep(200);
    const bodies = await savedBodies();
    out.u2_post = bodies.length ? bodies[bodies.length - 1] : null;
    out.u2_after_save_form = await formState(p);
    await p._ctx.close();
    } catch (e) { out.err_U2 = String(e).slice(0, 300); try { await p._ctx.close(); } catch (_) {} }
    try {
    // U3: while the question is shown Esc and the close button only dismiss it; only "Zavrieť aj tak" closes
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    await p.keyboard.press('Escape'); await sleep(100);
    out.u3_esc1 = [await dialogOpen(p), await confirmShown(p)];
    await p.keyboard.press('Escape'); await sleep(100);
    out.u3_esc2 = [await dialogOpen(p), await confirmShown(p)];
    await p.keyboard.press('Escape'); await sleep(100);
    out.u3_esc3 = [await dialogOpen(p), await confirmShown(p)];
    await closeBtn(p); await sleep(100);
    out.u3_close = [await dialogOpen(p), await confirmShown(p)];
    await closeBtn(p); await sleep(100);
    out.u3_close2 = [await dialogOpen(p), await confirmShown(p)];
    await p.evaluate(() => document.getElementById('scan_confirm_leave').click()); await sleep(150);
    out.u3_leave = await dialogOpen(p);
    await p._ctx.close();
    } catch (e) { out.err_U3 = String(e).slice(0, 300); try { await p._ctx.close(); } catch (_) {} }
    try {
    // U4: a new scan with open rows asks before it replaces them
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    const u4base = (await ctl('x=1')).scan_calls;
    await ctl('scenario=one');
    await p.setInputFiles('#scan_file', { name: 'r2.png', mimeType: 'image/png', buffer: PNG });
    await sleep(300);
    out.u4_asked = { shown: await confirmShown(p), text: await p.evaluate(() => document.getElementById('scan_confirm').textContent), calls: (await ctl('x=1')).scan_calls - u4base };
    await shot(p, 'u4-replace-question');
    await p.evaluate(() => document.getElementById('scan_replace_keep').click()); await sleep(100);
    out.u4_kept = { shown: await confirmShown(p), rows: await p.evaluate(() => scan.rows.length), calls: (await ctl('x=1')).scan_calls - u4base };
    await p.setInputFiles('#scan_file', { name: 'r2.png', mimeType: 'image/png', buffer: PNG });
    await sleep(300);
    await p.evaluate(() => document.getElementById('scan_replace_yes').click());
    await p.waitForFunction(() => scan.rows.length === 1, null, { timeout: 8000 });
    out.u4_replaced = { rows: await p.evaluate(() => scan.rows.length), calls: (await ctl('x=1')).scan_calls - u4base };
    await p._ctx.close();
    } catch (e) { out.err_U4 = String(e).slice(0, 300); try { await p._ctx.close(); } catch (_) {} }
    try {
    // U9: form.reset() refreshes the visible text; U12: observers of the edit forms do not pile up
    p = await open();
    out.u9 = await p.evaluate(async () => {
      const f = document.createElement('form'); f.id = 'tf';
      f.innerHTML = '<label>Dátum</label><input id="tf_date" type="date" value="2026-12-02" />';
      document.body.appendChild(f);
      await new Promise(r => setTimeout(r, 100));
      const t = () => document.getElementById('tf_date').previousElementSibling.querySelector('.u431-text').value;
      const res = { start: t() };
      document.getElementById('tf_date').value = '2026-12-09';
      res.set = t();
      f.reset();
      await new Promise(r => setTimeout(r, 100));
      res.afterReset = t(); res.realAfterReset = document.getElementById('tf_date').value;
      f.remove();
      return res;
    });
    const liveBefore = await p.evaluate(() => u431.live);
    await p.evaluate(async () => { list_mid_refuels.value = '7'; await loadRefuelsByMonth(); });
    for (let i = 0; i < 20; i++) { await p.evaluate(async () => { await editRefuel(1); }); await sleep(30); await p.evaluate(() => closeFormModal()); await sleep(30); }
    await sleep(200);
    out.u12 = { before: liveBefore, after: await p.evaluate(() => u431.live) };
    await p._ctx.close();
    } catch (e) { out.err_U9 = String(e).slice(0, 300); try { await p._ctx.close(); } catch (_) {} }
    try {
    // U11: an impossible calendar date from the scan is "not found": empty field, amber check mark, the fixed note
    p = await open();
    await openDialog(p);
    await scanOf(p, 'baddate');
    out.u11 = { text: await visText(p, 'r_date'), real: await real(p, 'r_date'), mark: await markInfo(p, 'r_date'), notes: await p.evaluate(() => document.getElementById('scan_notes').textContent) };
    await shot(p, 'u11-invalid-date-from-scan');
    await p._ctx.close();
    } catch (e) { out.err_U11 = String(e).slice(0, 300); try { await p._ctx.close(); } catch (_) {} }
    out.errors = errors;
  }
  await browser.close();
  console.log('RESULT' + JSON.stringify(results));
})().catch(e => { console.log('RESULT' + JSON.stringify({ fatal: String(e && e.stack || e) })); process.exit(0); });
"""


def run_combos(combos, shots: str = "") -> dict:
    with FakeServer() as server, tempfile.TemporaryDirectory() as tmp:
        receipt = Path(tmp) / "receipt.png"
        receipt.write_bytes(receipt_png(1))
        runner = Path(tmp) / "run.cjs"
        runner.write_text(RUNNER, encoding="utf-8")
        env = {**os.environ, "PW": PLAYWRIGHT, "CHROMIUM": CHROMIUM, "URL_": server.url, "RECEIPT": str(receipt), "COMBOS": json.dumps(combos), "SHOTS": shots, "HOME": tmp}
        result = subprocess.run([NODE, str(runner)], capture_output=True, text=True, timeout=300, env=env, cwd=tmp)
    line = next((l for l in result.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, result.stdout[-2000:] + result.stderr[-2000:]
    data = json.loads(line[6:])
    assert "fatal" not in data, data["fatal"]
    return data


@pytest.fixture(scope="module")
def runs():
    return run_combos([[1440, "light"], [390, "dark"]])


COMBOS = ["light-1440", "dark-390"]


@pytest.fixture(params=COMBOS)
def r(request, runs):
    return runs[request.param]


@needs_browser
def test_no_script_errors(r):
    assert r["dialogOpens"] is True
    assert r["errors"] == []


# ---- a ----
@needs_browser
def test_a_scan_date_shows_in_the_visible_field(r):
    assert r["a_one_real"] == "2026-12-03"
    assert r["a_one_text"] == "03.12.2026"
    assert r["a_seven_first_real"] == "2026-12-03" and r["a_seven_first_text"] == "03.12.2026"


@needs_browser
def test_a_switching_rows_updates_the_visible_field(r):
    assert r["a_switch_real"] == "2026-12-05" and r["a_switch_text"] == "05.12.2026"


@needs_browser
def test_a_a_date_the_scan_could_not_read_empties_the_visible_field(r):
    assert r["a_missing_real"] == "" and r["a_missing_text"] == ""
    assert r["a_missing_note"] == "chýba"
    assert r["a_missing_again_text"] == ""


# ---- b ----
@needs_browser
def test_b_check_mark_shows_on_the_visible_field(r):
    check = r["b_check"]
    assert "scan-check" in check["cls"]
    assert check["note"] and check["note"].startswith("z bločku")
    assert check["shadow"] != "none" and check["shadow"] == r["b_check_liters"]["shadow"]   # the same amber ring as the liters field
    assert r["b_plain"]["shadow"] == "none" or r["b_plain"]["shadow"] != check["shadow"]
    assert check["describedBy"]


@needs_browser
def test_b_missing_and_ok_marks_show_on_the_visible_field(r):
    assert "scan-missing" in r["b_missing"]["cls"] and r["b_missing"]["note"] == "chýba" and r["b_missing"]["borderStyle"] == "dashed"
    assert "scan-ok" in r["b_ok"]["cls"] and r["b_ok"]["note"] == "z bločku" and r["b_ok"]["shadow"] != "none"


@needs_browser
def test_b_typing_removes_the_mark_at_the_first_key(r):
    after = r["b_after_typing"]
    assert after["note"] is None and not any(c in after["cls"] for c in ("scan-ok", "scan-check", "scan-missing"))
    assert r["b_after_typing_blur"]["note"] is None


@needs_browser
def test_b_picking_a_day_removes_the_mark(r):
    after = r["b_after_pick"]
    assert after["note"] is None and not any(c in after["cls"] for c in ("scan-ok", "scan-check", "scan-missing"))
    assert r["b_after_pick_real"].startswith("2026-")


@needs_browser
def test_b_an_unreadable_typed_entry_removes_the_amber_mark_too(r):
    after = r["b_after_bad_typing"]
    assert after["note"] is None and "scan-missing" not in after["cls"]


# ---- c ----
@needs_browser
def test_c_esc_closes_only_the_calendar_then_the_guard_asks_once_then_the_dialog_closes(r):
    assert r["c_calendar_open"] is True
    assert r["c_esc1_pop"] is False and r["c_esc1_dialog"] is True and r["c_esc1_confirm"] is False
    assert r["c_esc2_dialog"] is True and r["c_esc2_confirm"] is True
    # round 1 (U3): the third Esc used to close the dialog and discard the rows; now it only dismisses the question (the owner chooses "Zavrieť aj tak")
    assert r["c_esc3_dialog"] is True


def _order(seq, wanted):
    index = [seq.index(w) for w in wanted]
    return index == sorted(index)


@needs_browser
def test_c_tab_order_with_the_list_shown(r):
    seq = r["c_tabs_list"]
    # button, list buttons ... "Ďalší", then the form with the calendar button after the date field
    assert _order(seq, ["#scan_next", "text:r_date", "cal:r_date"])
    # round 1 (U2): with only the list shown the save button is off, so Tab skips it
    for need in ("text:r_date", "cal:r_date", "#r_liters", "#r_price", "#r_city", "#r_foreign", "#r_odo"):
        assert need in seq, (need, seq)
    assert "#r_save" not in seq
    assert _order(seq, ["text:r_date", "cal:r_date", "#r_liters", "#r_price", "#r_city", "#r_foreign", "#r_odo"])


@needs_browser
def test_c_tab_order_with_a_row_open(r):
    seq = r["c_tabs_row"]
    for need in ("thumb", "#scan_back", "#scan_skip", "text:r_date", "cal:r_date", "#r_save"):
        assert need in seq, (need, seq)
    # receipt pane, then its two buttons, then the form (vehicle, date field, calendar button, liters ... save)
    assert _order(seq, ["thumb", "#scan_back", "#scan_skip", "#r_vehicle", "text:r_date", "cal:r_date", "#r_liters", "#r_price", "#r_city", "#r_foreign", "#r_odo", "#r_save"]), seq


# ---- d ----
def _inside_viewport(layout):
    return layout["left"] >= 0 and layout["top"] >= 0 and layout["right"] <= layout["vw"] and layout["bottom"] <= layout["vh"] and not layout["hscroll"]


@needs_browser
def test_d_calendar_is_inside_the_viewport_and_on_top(r):
    layout = r["d_layout"]
    assert _inside_viewport(layout), layout
    assert all(layout["onTop"]), layout
    assert int(layout["z"]) > int(layout["modalZ"])


@needs_browser
def test_d_zoomed_receipt_closes_the_calendar_and_the_calendar_still_sits_above_it(r):
    assert r["d_open_before_zoom"] is True
    assert r["d_after_zoom_click"] is False
    layout = r["d_layout_zoomed"]
    assert _inside_viewport(layout), layout
    assert all(layout["onTop"]), layout


# ---- e ----
@needs_browser
def test_e_edit_refuel_form_keeps_its_calendar(r):
    assert r["e_edit_has_calendar"] is True
    assert r["e_edit_text"] == "02.12.2026"


@needs_browser
def test_e_scan_off_is_the_old_dialog_with_the_calendar_only(r):
    assert r["e_off_scan_elements"] == 0
    assert r["e_off_calendar"] is True and r["e_off_text"] == ""
    assert "scan_cols" not in r["e_off_children"] and "scan_box" not in r["e_off_children"]


# ---- f ----
@needs_browser
def test_f_a_scanned_row_wins_over_a_typed_date(r):
    assert r["f_typed_real"] == "2026-12-05"
    assert r["f_after_scan_real"] == "2026-12-03" and r["f_after_scan_text"] == "03.12.2026"


@needs_browser
def test_f_an_invalid_typed_entry_is_cleared_by_the_next_scan(r):
    assert r["f_bad_hint_shown"] and r["f_bad_invalid"] == "true"
    assert r["f_hint_after_scan"] in (False, None)
    assert r["f_invalid_after_scan"] is None
    assert r["f_text_after_scan"] == "03.12.2026"


# ---- round 1 corrections ----
@needs_browser
def test_u1_closing_a_scanned_dialog_leaves_no_value_for_a_later_manual_entry(r):
    assert r["u1_asked"] is True and r["u1_closed"] is True
    assert r["u1_reopened"] == {"date": "", "real": "", "liters": "", "price": "", "city": "", "odo": "", "foreign": False}


@needs_browser
def test_u1_a_dialog_without_a_scan_row_keeps_its_values_as_before(r):
    assert r["u1_plain_closed"] is True
    assert r["u1_plain_kept"]["liters"] == "5" and r["u1_plain_kept"]["city"] == "Zvolen"


@needs_browser
def test_u1_the_scan_switched_off_under_a_loaded_row_empties_the_form(r):
    assert r["u1_off"] == {"date": "", "real": "", "liters": "", "price": "", "city": "", "odo": "", "foreign": False}


@needs_browser
def test_u2_an_odometer_typed_on_one_row_never_reaches_another_row_or_the_saved_record(r):
    empty = {"date": "", "real": "", "liters": "", "price": "", "city": "", "odo": "", "foreign": False}
    assert r["u2_list_save_disabled"] is True and r["u2_row_save_disabled"] is False
    assert r["u2_back"] == empty and r["u2_back_save_disabled"] is True
    assert r["u2_rowB_odo"] == ""
    assert r["u2_skip"] == empty
    body = r["u2_post"]
    assert body is not None and body["odometer_km"] is None and body["liters"] == 22.1 and body["refuel_date"] == "2026-12-07"
    assert r["u2_after_save_form"]["odo"] == "" and r["u2_after_save_form"]["liters"] == ""


@needs_browser
def test_u3_the_question_cannot_be_bypassed_by_esc_or_the_close_button(r):
    assert r["u3_esc1"] == [True, True] and r["u3_esc2"] == [True, False] and r["u3_esc3"] == [True, True]
    assert r["u3_close"] == [True, False] and r["u3_close2"] == [True, True]
    assert r["u3_leave"] is False


@needs_browser
def test_u4_a_new_scan_asks_before_it_replaces_open_rows(r):
    assert r["u4_asked"]["shown"] is True and "Nahradiť" in r["u4_asked"]["text"] and "Ponechať" in r["u4_asked"]["text"]
    assert r["u4_asked"]["calls"] == 0                               # nothing was sent before the answer
    assert r["u4_kept"] == {"shown": False, "rows": 7, "calls": 0}
    assert r["u4_replaced"] == {"rows": 1, "calls": 1}


@needs_browser
def test_u9_form_reset_refreshes_the_visible_date_text(r):
    assert r["u9"] == {"start": "02.12.2026", "set": "09.12.2026", "afterReset": "02.12.2026", "realAfterReset": "2026-12-02"}


@needs_browser
def test_u12_edit_dialogs_opened_twenty_times_do_not_leak_field_observers(r):
    assert r["u12"]["after"] <= r["u12"]["before"] + 2, r["u12"]


@needs_browser
def test_u11_an_impossible_date_from_the_scan_empties_the_field_with_a_check_mark_and_a_fixed_note(r):
    u11 = r["u11"]
    assert u11["text"] == "" and u11["real"] == ""
    assert "scan-check" in u11["mark"]["cls"] and u11["mark"]["note"] == "z bločku – skontroluj: Dátum z bločku nie je platný dátum."
    assert "Dátum z bločku nie je platný dátum." in u11["notes"]
