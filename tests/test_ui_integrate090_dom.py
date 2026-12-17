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
    async function open(scanOn = true, opts = {}) {
      await ctl('refuse=0&scan=' + (scanOn ? 'on' : 'off') + '&scenario=one');
      const ctx = await browser.newContext({ viewport: { width, height: opts.height || (width < 600 ? 800 : 900) }, hasTouch: !!opts.touch });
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
    const rowButton = async (page, n) => { await page.evaluate(i => document.querySelectorAll('#scan_table tbody button')[i].click(), n); await sleep(450); };   // page round 5 (PG9-1): for 400 ms after a row opens the card ignores the pointer, so the next real click waits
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
    await p.waitForFunction(() => /Zostáv/i.test(document.getElementById('scan_msg').textContent), null, { timeout: 8000 }).catch(() => {});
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

    try {
    // ---- page round 2 ----
    const noteCount = page => page.evaluate(() => document.querySelectorAll('.scan-mark').length);
    const centre = async (page, sel) => page.evaluate(s => { const e = document.querySelector(s); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; }, sel);
    // PG1 (c): a double click on "Uložiť", a stray click on the tick and Tab while only the list is shown
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    const bodiesBefore = (await savedBodies()).length;
    const sv = await p.evaluate(() => { const e = document.getElementById('r_save'); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; });
    await p.mouse.click(sv.x, sv.y);
    await p.waitForFunction(() => scan.current < 0 && /Zostáv/i.test(document.getElementById('scan_msg').textContent), null, { timeout: 8000 });
    await p.mouse.click(sv.x, sv.y);                       // the second click of the double click, after the layout changed
    const tickAt = await centre(p, '#r_foreign');
    await p.mouse.click(tickAt.x, tickAt.y);               // and a stray one on the tick
    await sleep(150);
    out.pg1_list = await p.evaluate(() => ({ tick: r_foreign.checked, inert: document.getElementById('scan_fields').inert, active: document.activeElement && document.activeElement.id }));
    await rowButton(p, 1);                                 // Trnava: not foreign
    out.pg1_next = { tick: await p.evaluate(() => r_foreign.checked), note: await p.evaluate(() => !!document.getElementById('fe_r_foreign')), saved: (await savedBodies()).length - bodiesBefore };
    await backToList(p);
    await p.evaluate(() => document.getElementById('scan_btn').focus());
    const tabbed = [];
    for (let i = 0; i < 30; i++) { await p.keyboard.press('Tab'); tabbed.push(await p.evaluate(() => { const a = document.activeElement; return !!(a && a.closest && a.closest('#scan_fields')); })); }
    out.pg1_tab_into_form = tabbed.some(Boolean);
    await shot(p, 'pg1-list-inert');
    await p._ctx.close();

    // PG2: a refused save keeps every scan mark; editing one field clears only that mark
    p = await open();
    await openDialog(p);
    await scanOf(p, 'nodate');
    await rowButton(p, 0);                                 // the date is missing: empty
    const marksBefore = await noteCount(p);
    await p.evaluate(() => document.getElementById('r_save').click());
    await sleep(250);
    out.pg2_empty_date = { before: marksBefore, after: await noteCount(p), error: await p.evaluate(() => (document.getElementById('fe_err_r_date') || {}).textContent || null), liters: !!(await p.evaluate(() => document.getElementById('fe_r_liters'))) };
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.type('5.12.2026'); await p.keyboard.press('Tab'); await sleep(150);
    await ctl('refuse=404');
    await p.evaluate(() => document.getElementById('r_save').click());
    await sleep(400);
    out.pg2_server = { count: await noteCount(p), liters: await p.evaluate(() => !!document.getElementById('fe_r_liters')), price: await p.evaluate(() => !!document.getElementById('fe_r_price')), sticky: await p.evaluate(() => scan.rows[0].state), real: await real(p, 'r_date') };
    await ctl('refuse=0');
    const n0 = await noteCount(p);
    await p.fill('#r_liters', '12');
    out.pg2_edit_one = { dropped: n0 - await noteCount(p), liters: await p.evaluate(() => !!document.getElementById('fe_r_liters')), price: await p.evaluate(() => !!document.getElementById('fe_r_price')) };
    // picking the day that is already selected is an edit of that field too
    await scanOf(p, 'marks');
    await rowButton(p, 0);
    out.pg2_pick_before = await p.evaluate(() => !!document.getElementById('fe_r_date'));
    await p.evaluate(() => document.querySelector('#r_date').previousElementSibling.querySelector('.u431-open').click()); await sleep(150);
    await p.evaluate(() => document.querySelector('.u431-d[aria-selected="true"]').click()); await sleep(450);
    out.pg2_pick_after = await p.evaluate(() => !!document.getElementById('fe_r_date'));
    await p._ctx.close();

    // PG3: a value read without doubt is calm (neutral note, nothing on the field, neutral banner); check and missing stay amber
    p = await open();
    await openDialog(p);
    await scanOf(p, 'marks');
    const probe = (page, sel, prop, v) => page.evaluate(([sel, prop, v]) => { const d = document.createElement('div'); d.style[prop] = 'var(' + v + ')'; document.body.appendChild(d); const want = getComputedStyle(d)[prop]; d.remove(); return getComputedStyle(document.querySelector(sel))[prop] === want; }, [sel, prop, v]);
    const calmInfo = async () => ({
      banner_bg_warn: await probe(p, '.scan-compare', 'backgroundColor', '--warn-bg'), banner_color_warn: await probe(p, '.scan-compare', 'color', '--warn'),
      note_color_warn: await probe(p, '#fe_r_date', 'color', '--warn'), note_bg_warn: await probe(p, '#fe_r_date', 'backgroundColor', '--warn-bg'),
      note_color_muted: await probe(p, '#fe_r_date', 'color', '--muted'), note: await p.evaluate(() => document.getElementById('fe_r_date').textContent),
      shadow: await p.evaluate(`getComputedStyle(${vis('r_date')}).boxShadow`), calmClass: await p.evaluate(() => document.querySelector('.scan-compare').classList.contains('scan-calm')),
      text: await p.evaluate(() => document.querySelector('.scan-compare').textContent) });
    await rowButton(p, 2);                                 // every mark ok
    out.pg3_ok = await calmInfo();
    await shot(p, 'pg3-calm');
    await backToList(p);
    await rowButton(p, 0);                                 // check marks
    out.pg3_check = await calmInfo();
    await shot(p, 'pg3-amber');
    await p._ctx.close();

    // PG4: what was typed in the odometer before the first row stays; later rows start clean
    p = await open();
    await openDialog(p);
    await p.fill('#r_odo', '4321');
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    out.pg4_first = await p.evaluate(() => r_odo.value);
    await backToList(p);
    out.pg4_list = await p.evaluate(() => r_odo.value);
    await rowButton(p, 1);
    out.pg4_second = await p.evaluate(() => r_odo.value);
    await p._ctx.close();
    p = await open();
    await openDialog(p);
    await p.fill('#r_odo', '4321');
    await scanOf(p, 'one');
    out.pg4_single = await p.evaluate(() => r_odo.value);
    await p._ctx.close();

    // PG5: the calendar leaves with its dialog, with a scan and follows a value set by a script
    p = await open();
    await openDialog(p);
    const opener = () => p.evaluate(() => document.querySelector('#r_date').previousElementSibling.querySelector('.u431-open').click());
    await opener(); await sleep(150);
    const title = await centre(p, '.u431-hd b');
    await p.mouse.click(title.x, title.y);                 // the focus falls to the page inside the calendar
    await p.keyboard.press('Escape'); await sleep(150);
    out.pg5_esc = { pop: await popOpen(p), days: await p.evaluate(() => [...document.querySelectorAll('.u431-d')].filter(b => { const r = b.getBoundingClientRect(); return r.width > 0 && b.offsetParent !== null && !b.closest('[hidden]'); }).length), dialog: await dialogOpen(p) };
    await opener(); await sleep(150);
    await p.evaluate(() => { document.getElementById('r_date').value = '2026-11-05'; }); await sleep(100);
    out.pg5_script = await p.evaluate(() => { const b = document.querySelector('.u431-d[aria-selected="true"]'); return { sel: b && b.dataset.iso, title: document.querySelector('.u431-hd b').textContent }; });
    await closeBtn(p); await sleep(150);
    out.pg5_close = await popOpen(p);
    await openDialog(p);
    await opener(); await sleep(150);
    await ctl('scenario=one');
    await p.setInputFiles('#scan_file', { name: 'r.png', mimeType: 'image/png', buffer: PNG });
    await sleep(100);
    out.pg5_scan = await popOpen(p);
    await p.waitForFunction(() => !!document.getElementById('scan_readout'), null, { timeout: 8000 });
    await sleep(300);
    // PG6e: with one draft the form opens and the focus is in the date field
    out.pg6e = await p.evaluate(() => { const a = document.activeElement; return { cls: a && a.className, id: a && a.id, inDate: !!(a && a.closest && a.closest('#r_date') === null && a === document.getElementById('r_date').previousElementSibling.querySelector('.u431-text')) }; });
    // PG6i: the save button is in reach without scrolling the card
    out.pg6i = await p.evaluate(() => { const b = document.getElementById('r_save').getBoundingClientRect(); return { top: b.top, bottom: b.bottom, h: window.innerHeight, disabled: document.getElementById('r_save').disabled }; });
    await shot(p, 'pg6i-save-reach');
    // PG6h: today's day number is in the text colour
    await opener(); await sleep(150);
    out.pg6h = await p.evaluate(() => { const t = document.querySelector('.u431-d[aria-current="date"]'); const h = document.querySelector('.u431-hd b'); return t ? { day: getComputedStyle(t).color, text: getComputedStyle(h).color } : null; });
    await p._ctx.close();

    // PG6f and the form of the edit dialog: the hint beside the disabled save; the edit dialog has no sticky save
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    out.pg6f = await p.evaluate(() => { const h = document.getElementById('scan_save_hint'); const r = h.getBoundingClientRect(); return { text: h.textContent, shown: !h.hidden && r.height > 0, disabled: document.getElementById('r_save').disabled }; });
    await p.evaluate(async () => { closeModalById('modal_refuel'); });
    await p._ctx.close();
    } catch (e) { out.err_PG = String(e).slice(0, 400); try { await p._ctx.close(); } catch (_) {} }

    try {
    // ---- page round 3 (PG7) ----
    const centre = async (page, sel) => page.evaluate(s => { const e = document.querySelector(s); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; }, sel);
    const live = page => page.evaluate(() => ({ inert: document.getElementById('scan_fields').inert === true, hintHidden: document.getElementById('scan_save_hint').hidden, saveOff: document.getElementById('r_save').disabled, opacity: getComputedStyle(document.getElementById('scan_fields')).opacity }));
    const clickAt = async (page, sel) => { const c = await centre(page, sel); await page.mouse.click(c.x, c.y); };
    const manualEntry = async page => {
      await clickAt(page, '#r_liters'); await page.keyboard.type('12.5');
      await clickAt(page, '#r_price'); await page.keyboard.type('20.4');
      await page.evaluate(`${vis('r_date')}.focus()`); await page.keyboard.type('5.12.2026'); await page.keyboard.press('Tab');
      const before = (await savedBodies()).length;
      await clickAt(page, '#r_save');
      await sleep(400);
      const bodies = await savedBodies();
      return { n: bodies.length - before, body: bodies[bodies.length - 1], liters: await page.evaluate(() => r_liters.value) };
    };
    for (const way of ['button', 'esc', 'reset']) {
      p = await open();
      await openDialog(p);
      await scanOf(p, 'seven');
      out['pg7_list_' + way] = await live(p);
      if (way === 'button') { await closeBtn(p); await sleep(100); await p.evaluate(() => document.getElementById('scan_confirm_leave').click()); }
      else if (way === 'esc') { await p.keyboard.press('Escape'); await sleep(100); await p.evaluate(() => document.getElementById('scan_confirm_leave').click()); }
      else { await p.evaluate(() => { scanReset(); closeModalById('modal_refuel'); }); }
      await sleep(150);
      await openDialog(p);
      out['pg7_' + way] = { ...(await live(p)), open: await dialogOpen(p) };
      out['pg7_' + way + '_manual'] = await manualEntry(p);
      await p._ctx.close();
    }
    // PG7-4: the sticky save button at the end of the card
    p = await open();
    await openDialog(p);
    await scanOf(p, 'one');
    out.pg7_sticky = await p.evaluate(async () => {
      const card = document.querySelector('#modal_refuel .modal-card'), save = document.getElementById('r_save');
      const res = {};
      for (const [name, top] of [['top', 0], ['mid', Math.max(0, (card.scrollHeight - card.clientHeight) / 2)], ['end', card.scrollHeight]]) {
        card.scrollTop = top; await new Promise(r => setTimeout(r, 60));
        const c = card.getBoundingClientRect(), b = save.getBoundingClientRect();
        const lastField = document.getElementById('r_odo').getBoundingClientRect();
        res[name] = { scrollable: card.scrollHeight > card.clientHeight, saveBottomGap: Math.round(c.bottom - b.bottom), saveInside: b.top >= c.top && b.bottom <= c.bottom + 1, odoClear: lastField.bottom <= b.top + 1 || lastField.top >= b.bottom };
      }
      return res;
    });
    await p.evaluate(() => { const c = document.querySelector('#modal_refuel .modal-card'); c.scrollTop = 120; });
    await sleep(100);
    await shot(p, 'pg7-sticky-mid');
    await p.evaluate(() => { const c = document.querySelector('#modal_refuel .modal-card'); c.scrollTop = c.scrollHeight; });
    await sleep(100);
    await shot(p, 'pg7-sticky-end');
    await p._ctx.close();
    } catch (e) { out.err_PG7 = String(e).slice(0, 400); try { await p._ctx.close(); } catch (_) {} }

    try {
    // ---- page round 4 (PG8) ----
    const ctr = async (page, sel) => page.evaluate(s => { const e = document.querySelector(s); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; }, sel);
    const writes = async () => (await ctl('x=1')).writes;
    const setText = (page, id, v) => page.evaluate(([id, v]) => { const t = document.getElementById(id).previousElementSibling.querySelector('.u431-text'); t.value = v; }, [id, v]);   // typed, no event, no blur
    const realOf = (page, id) => page.evaluate(i => document.getElementById(i).value, id);

    // PG8-1: a save commits the typed text first (no blur, no input event), or refuses
    p = await open();
    const w0 = (await writes()).length;
    await setText(p, 'holiday_date', '20.12.26'); await p.evaluate(() => { holiday_name.value = 'X'; });
    await p.evaluate(() => createHoliday()); await sleep(250);
    await setText(p, 't_date', '20.12.26'); await setText(p, 't_date_to', '22.12.26');
    await p.evaluate(() => { t_mid.value = '7'; t_start.value = 'A'; t_end.value = 'B'; t_dist.value = '10'; });
    await p.evaluate(() => createTrip()); await sleep(300);
    await openDialog(p);
    await setText(p, 'r_date', '20.12.26'); await p.evaluate(() => { r_liters.value = '10'; r_vehicle.value = '1'; });
    await p.evaluate(() => document.getElementById('r_save').click()); await sleep(300);
    out.pg81_refuel_saved = (await savedBodies()).slice(-1)[0].refuel_date;
    await p.evaluate(() => editRefuel(1)); await sleep(250);
    await setText(p, 'edit_refuel_date', '21.12.26');
    await p.evaluate(() => submitFormModal()); await sleep(300);
    await p.evaluate(() => editTrip(5, { id: 5, month_plan_id: 7, trip_date: '2026-12-02', trip_end_date: '2026-12-03', start_address: 'A', end_address: 'B', distance_km: 10, note: '' })); await sleep(250);
    await setText(p, 'edit_trip_date', '21.12.26'); await setText(p, 'edit_trip_date_to', '23.12.26');
    await p.evaluate(() => submitFormModal()); await sleep(300);
    const wl = (await writes()).slice(w0);
    out.pg81_writes = wl.map(w => [w.method, w.path, w.body.holiday_date || w.body.trip_date || w.body.refuel_date || null, w.body.trip_end_date || null]);
    // garbage: refused, nothing sent, the field shows its error
    const w1 = (await writes()).length;
    await p.evaluate(() => editTrip(5, { id: 5, month_plan_id: 7, trip_date: '2026-12-02', trip_end_date: '2026-12-03', start_address: 'A', end_address: 'B', distance_km: 10, note: '' })); await sleep(250);
    await setText(p, 'edit_trip_date_to', 'zzz');
    await p.evaluate(() => submitFormModal()); await sleep(250);
    out.pg81_garbage_edit = { sent: (await writes()).length - w1, bad: await p.evaluate(() => document.getElementById('edit_trip_date_to').u431Field.bad), real: await realOf(p, 'edit_trip_date_to') };
    await p.evaluate(() => closeFormModal());
    await setText(p, 'holiday_date', 'zzz'); await p.evaluate(() => createHoliday()); await sleep(200);
    await setText(p, 't_date', '20.12.26'); await setText(p, 't_date_to', 'zzz'); await p.evaluate(() => createTrip()); await sleep(200);
    await setText(p, 'r_date', 'zzz'); await p.evaluate(() => document.getElementById('r_save').click()); await sleep(200);
    out.pg81_garbage_create = { sent: (await writes()).length - w1, holiday: await p.evaluate(() => holiday_date.u431Field.bad), tripTo: await p.evaluate(() => t_date_to.u431Field.bad), refuel: await p.evaluate(() => r_date.u431Field.bad), err: await p.evaluate(() => !!document.getElementById('fe_r_date')) };
    await p._ctx.close();
    // real keyboard, scanned date replaced by a typed one, no blur: the typed date is saved and the holder follows at once
    p = await open();
    await openDialog(p);
    await scanOf(p, 'one');
    await p.evaluate(`${vis('r_date')}.focus()`);
    await p.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
    await p.keyboard.type('20.12.2026');
    out.pg81_holder_follows = await realOf(p, 'r_date');
    const w2 = (await writes()).length;
    await p.evaluate(() => document.getElementById('r_save').click()); await sleep(400);
    out.pg81_typed_saved = (await writes()).length === w2 ? (await savedBodies()).slice(-1)[0].refuel_date : (await writes()).slice(w2)[0].body.refuel_date;
    await p._ctx.close();

    // PG8-2: only the list shown: Tab and Shift+Tab never leave the dialog and never reach an inert field
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    const trail = async key => { const r = []; for (let i = 0; i < 30; i++) { await p.keyboard.press(key); r.push(await p.evaluate(() => { const a = document.activeElement; return { inDialog: !!(a && a.closest && a.closest('#modal_refuel')), inert: !!(a && a.closest && a.closest('[inert]')) }; })); } return r; };
    await p.evaluate(() => document.getElementById('scan_btn').focus());
    const fwd = await trail('Tab');
    await p.evaluate(() => document.querySelector('#modal_refuel .modal-head button').focus());
    const back = await trail('Shift+Tab');
    out.pg82 = { fwdOut: fwd.filter(x => !x.inDialog).length, fwdInert: fwd.filter(x => x.inert).length, backOut: back.filter(x => !x.inDialog).length, backInert: back.filter(x => x.inert).length };
    // PG8-4: no save button, the hint is in view, rows are not covered
    out.pg84_list = await p.evaluate(() => {
      const save = document.getElementById('r_save'), hint = document.getElementById('scan_save_hint'), h = hint.getBoundingClientRect();
      const rows = [...document.querySelectorAll('#scan_table tbody button')].filter(b => b.textContent === 'Skontrolovať');
      const covered = rows.filter(b => { const r = b.getBoundingClientRect(); if (r.bottom > window.innerHeight || r.top < 0) return false; const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return !(e && (e === b || b.contains(e))); }).length;
      return { saveDisplay: getComputedStyle(save).display, hintInView: h.top >= 0 && h.bottom <= window.innerHeight && h.height > 0, covered, rows: rows.length };
    });
    await shot(p, 'pg84-list-only');
    await rowButton(p, 0);
    out.pg84_row = await p.evaluate(() => ({ saveDisplay: getComputedStyle(document.getElementById('r_save')).display, hintHidden: document.getElementById('scan_save_hint').hidden }));
    // PG8-5 on a row opened from the list: the readout is in view
    out.pg85_row = await p.evaluate(() => { const c = document.querySelector('#modal_refuel .modal-card'), d = document.getElementById('scan_readout').getBoundingClientRect(); return { top: d.top, h: window.innerHeight, scrollTop: c.scrollTop }; });
    // PG8-11: a double click on "Skontrolovať" does not skip anything
    await backToList(p);
    const dbl = [];
    for (const n of [0, 2]) {
      await p.evaluate(i => document.querySelectorAll('#scan_table tbody button')[i].scrollIntoView({ block: 'center' }), n);
      const b = await p.evaluate(i => { const r = document.querySelectorAll('#scan_table tbody button')[i].getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; }, n);
      await p.mouse.dblclick(b.x, b.y); await sleep(700);
      dbl.push(await p.evaluate(() => scan.rows.map(r => r.state).join(',')));
      await backToList(p);
    }
    out.pg811 = dbl;
    await p._ctx.close();

    // PG8-3 / PG8-5: Tab trail after a scan and in the idle dialog; the focused field is never under the save button; the readout is in view after a single scan
    const trailCover = async page => {
      await page.evaluate(() => document.getElementById('r_vehicle').focus());
      const res = [];
      for (let i = 0; i < 14; i++) {
        res.push(await page.evaluate(() => {
          const a = document.activeElement, save = document.getElementById('r_save');
          const vis = a.classList && a.classList.contains('u431-text') ? a : a;
          const r = vis.getBoundingClientRect(), s = save.getBoundingClientRect(), c = document.querySelector('#modal_refuel .modal-card').getBoundingClientRect();
          const cover = save.hidden || a === save || save.contains(a) ? 0 : Math.max(0, Math.min(r.bottom, s.bottom) - Math.max(r.top, s.top));
          return { id: a.id || a.className, cover, inCard: r.top >= c.top - 1 && r.bottom <= c.bottom + 1 };
        }));
        await page.keyboard.press('Tab');
      }
      return res;
    };
    p = await open();
    await openDialog(p);
    out.pg83_idle = await trailCover(p);
    await p._ctx.close();
    p = await open();
    await openDialog(p);
    await scanOf(p, 'one');
    out.pg85_single = await p.evaluate(() => { const c = document.querySelector('#modal_refuel .modal-card'), d = document.getElementById('scan_readout').getBoundingClientRect(); return { top: d.top, h: window.innerHeight, scrollTop: c.scrollTop, focus: document.activeElement.className.includes('u431-text') && document.activeElement === document.getElementById('r_date').previousElementSibling.querySelector('.u431-text') }; });
    out.pg83_scan = await trailCover(p);
    // PG8-8b: the sentence "Tankovanie bolo uložené." is on the screen once
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    const sv2 = await ctr(p, '#r_save');
    await p.mouse.click(sv2.x, sv2.y);
    await p.waitForFunction(() => scan.current < 0 && /Zostáva/.test(document.getElementById('scan_msg').textContent), null, { timeout: 8000 });
    out.pg88b = await p.evaluate(() => ['save_notice', 'modal_refuel_msg', 'scan_msg'].map(id => (document.getElementById(id).textContent.match(/Tankovanie bolo uložené\./g) || []).length).reduce((a, b) => a + b, 0));
    await p._ctx.close();
    p = await open();
    await openDialog(p);
    await scanOf(p, 'seven');
    await rowButton(p, 2);                                  // the foreign row: its tick and the amber note are reachable
    await p.evaluate(() => document.getElementById('r_city').focus());
    await p.keyboard.press('Tab');
    out.pg83_foreign = await p.evaluate(() => { const a = document.activeElement, n = document.getElementById('fe_r_foreign'), s = document.getElementById('r_save').getBoundingClientRect(); const ar = a.getBoundingClientRect(), nr = n ? n.getBoundingClientRect() : null; const over = r => Math.max(0, Math.min(r.bottom, s.bottom) - Math.max(r.top, s.top)); return { id: a.id, cover: over(ar), noteCover: nr ? over(nr) : null, note: !!n }; });
    await p._ctx.close();

    // PG8-9: after a busy answer the focus is on the message line and returns to the scan button when the wait ends
    p = await open();
    await openDialog(p);
    await ctl('scanfail=429');
    await p.setInputFiles('#scan_file', { name: 'r.png', mimeType: 'image/png', buffer: PNG });
    await p.waitForFunction(() => /zaneprázdnené/.test(document.getElementById('scan_msg').textContent), null, { timeout: 8000 });
    await sleep(150);
    out.pg89_during = await p.evaluate(() => ({ active: document.activeElement.id || document.activeElement.tagName, inDialog: !!document.activeElement.closest('#modal_refuel'), btnDisabled: document.getElementById('scan_btn').disabled }));
    await sleep(2600);
    out.pg89_after = await p.evaluate(() => ({ active: document.activeElement.id || document.activeElement.tagName, msg: document.getElementById('scan_msg').textContent }));
    await ctl('scanfail=0');
    await p._ctx.close();

    // PG8-10: one click on Save lands after an invalid typed date; the calendar leaves with focus and with Esc; the list and the question close it
    p = await open();
    await p.evaluate(() => openAddTrip()); await sleep(150);
    await p.evaluate(() => { window.__clicks = 0; const orig = window.createTrip; window.createTrip = function () { window.__clicks += 1; return orig.apply(this, arguments); }; });
    const tx = await p.evaluate(`(() => { const e = ${vis('t_date')}; e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; })()`);
    await p.mouse.click(tx.x, tx.y);
    await p.keyboard.type('zzz');
    const sb = await ctr(p, '#t_save');
    await p.mouse.click(sb.x, sb.y);
    await sleep(250);
    out.pg810a = await p.evaluate(() => window.__clicks);
    await p.evaluate(() => closeModalById('modal_trip'));
    await openDialog(p);
    await p.evaluate(() => document.querySelector('#r_date').previousElementSibling.querySelector('.u431-open').click()); await sleep(150);
    await p.evaluate(`${vis('r_date')}.focus()`);
    const tabs = [];
    await p.keyboard.press('Tab'); tabs.push(await popOpen(p));
    await p.keyboard.press('Tab'); await sleep(100); tabs.push(await popOpen(p));
    out.pg810b = tabs;
    await p.evaluate(() => document.querySelector('#r_date').previousElementSibling.querySelector('.u431-open').click()); await sleep(150);
    const tt = await ctr(p, '.u431-hd b');
    await p.mouse.click(tt.x, tt.y);
    await p.keyboard.press('Escape'); await sleep(100);
    out.pg810c = [await popOpen(p), await dialogOpen(p)];
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    await p.evaluate(() => document.querySelector('#r_date').previousElementSibling.querySelector('.u431-open').click()); await sleep(150);
    await p.evaluate(() => { scanReceipt({ type: 'image/png', size: 10, name: 'x.png' }); }); await sleep(150);
    out.pg810d = [await popOpen(p), await confirmShown(p)];
    await p._ctx.close();
    } catch (e) { out.err_PG8 = String(e).slice(0, 500); try { await p._ctx.close(); } catch (_) {} }

    try {
    // ---- page round 5 (PG9) ----
    const visTop = id => `document.getElementById('${id}').previousElementSibling.querySelector('.u431-text')`;
    if (width < 600) {
      // PG9-1: a double click / double tap on the button that opened a row never reaches what appeared under it
      const trials = [];
      for (const height of [800, 844]) {
        p = await open(true, { height, touch: true });
        await openDialog(p);
        for (const mode of ['mouse', 'touch']) {
          for (const target of [1, 2, 'next']) {
            for (const gap of [0, 150]) {
              await scanOf(p, 'seven');
              const sel = target === 'next' ? '#scan_next' : `#scan_table tbody tr:nth-child(${target + 1}) button`;
              const before = (await savedBodies()).length;
              // the button is scrolled to the place where the sticky save button appears once the row has opened (bottom of the card)
              const at = await p.evaluate(s => { const e = document.querySelector(s), card = document.querySelector('#modal_refuel .modal-card'); e.scrollIntoView({ block: 'end' }); const c = card.getBoundingClientRect(); let r = e.getBoundingClientRect(); card.scrollTop -= (c.bottom - 41) - (r.y + r.height / 2); r = e.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2, fromBottom: Math.round(c.bottom - (r.y + r.height / 2)) }; }, sel);
              const hit = () => mode === 'mouse' ? p.mouse.click(at.x, at.y) : p.touchscreen.tap(at.x, at.y);
              await hit(); await sleep(gap); await hit(); await sleep(700);
              trials.push({ height, mode, target, gap, fromBottom: at.fromBottom, saved: (await savedBodies()).length - before, skipped: await p.evaluate(() => scan.rows.filter(r => r.state === 'skipped').length), question: await p.evaluate(() => { const q = document.getElementById('scan_confirm_leave'); return !!q && !document.getElementById('scan_confirm').hidden; }), open: await p.evaluate(() => scan.current) });
            }
          }
        }
        // one deliberate tap on the save button 500 ms after a row opened saves it
        await scanOf(p, 'seven');
        const b0 = (await savedBodies()).length;
        const row = await p.evaluate(() => { const e = document.querySelector('#scan_table tbody tr:nth-child(1) button'); e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
        await p.touchscreen.tap(row.x, row.y); await sleep(550);
        const sv = await p.evaluate(() => { const e = document.getElementById('r_save'); const r = e.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
        await p.touchscreen.tap(sv.x, sv.y); await sleep(600);
        trials.push({ height, deliberate: (await savedBodies()).length - b0 });
        await p._ctx.close();
      }
      out.pg91 = trials;
      // PG9-2: after a multi scan, a save, Preskočiť and Späť the top of the list is in view
      out.pg92 = [];
      for (const height of [800, 844]) {
        p = await open(true, { height });
        await openDialog(p);
        const snap = label => p.evaluate(l => { const c = document.querySelector('#modal_refuel .modal-card'); const inV = id => { const e = typeof id === 'string' ? document.getElementById(id) : id; if (!e) return false; const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= window.innerHeight && r.height > 0; }; return { label: l, scrollTop: c.scrollTop, hint: inV('scan_save_hint'), summary: inV('scan_summary'), row1: inV(document.querySelector('#scan_table tbody tr:nth-child(1)')), focus: document.activeElement.id || document.activeElement.tagName }; }, label);
        await scanOf(p, 'seven');
        out.pg92.push({ height, ...(await snap('scan')) });
        await rowButton(p, 0);
        await sleep(500);
        const sv = await p.evaluate(() => { const e = document.getElementById('r_save'); const r = e.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
        await p.mouse.click(sv.x, sv.y);
        await p.waitForFunction(() => scan.current < 0 && /Zostáv/.test(document.getElementById('scan_msg').textContent), null, { timeout: 8000 });
        await sleep(200);
        out.pg92.push({ height, ...(await snap('save')) });
        await rowButton(p, 1);
        await p.evaluate(() => document.getElementById('scan_skip').click()); await sleep(200);
        out.pg92.push({ height, ...(await snap('skip')) });
        await rowButton(p, 2);
        await p.evaluate(() => document.getElementById('scan_back').click()); await sleep(200);
        out.pg92.push({ height, ...(await snap('back')) });
        await p._ctx.close();
      }
    }
    // PG9-3: the sticky red line never covers a field reached by Shift+Tab or the refused field itself
    out.pg93 = [];
    for (const height of (width < 600 ? [800, 844] : [900])) {
      p = await open(true, { height });
      await p.evaluate(() => openAddTrip()); await sleep(150);
      await p.evaluate(`${visTop('t_date')}.focus()`);
      await p.evaluate(() => document.getElementById('t_save').click()); await sleep(300);         // "Vyber dátum jazdy." and the field is marked and focused
      const cov = () => p.evaluate(() => { const line = document.getElementById('modal_trip_msg').getBoundingClientRect(); const a = document.activeElement; const r = a.getBoundingClientRect(); return { id: a.id || a.className, covered: Math.max(0, Math.min(r.bottom, line.bottom) - Math.max(r.top, line.top)), lineH: line.height }; });
      const refused = await p.evaluate(() => { const line = document.getElementById('modal_trip_msg').getBoundingClientRect(); const t = document.getElementById('t_date').previousElementSibling.querySelector('.u431-text').getBoundingClientRect(); return { lineH: line.height, covered: Math.max(0, Math.min(t.bottom, line.bottom) - Math.max(t.top, line.top)), fieldH: t.height }; });
      await p.evaluate(() => { const c = document.querySelector('#modal_trip .modal-card'); c.scrollTop = c.scrollHeight; document.getElementById('t_save').focus({ preventScroll: true }); });
      const trail = [];
      for (let i = 0; i < 14; i++) { await p.keyboard.press('Shift+Tab'); trail.push(await cov()); }
      out.pg93.push({ height, refused, worst: Math.max(...trail.map(t => t.covered)), steps: trail.length, lineShown: trail.some(t => t.lineH > 0), worstAt: trail.filter(t => t.covered > 0).map(t => t.id + ':' + Math.round(t.covered)) });
      await p._ctx.close();
    }
    // PG9-4: the disabled sticky save is opaque
    p = await open(true, { height: width < 600 ? 800 : 900 });
    await openDialog(p);
    await scanOf(p, 'one');
    out.pg94 = await p.evaluate(() => { scan.running = true; scanSyncSave(); const cs = getComputedStyle(document.getElementById('r_save')); const r = { opacity: cs.opacity, bg: cs.backgroundColor, disabled: document.getElementById('r_save').disabled }; scan.running = false; scanSyncSave(); return r; });
    await shot(p, 'pg94-sticky');
    await p.evaluate(() => { const c = document.querySelector('#modal_refuel .modal-card'); c.scrollTop = c.scrollHeight; }); await sleep(100);
    await shot(p, 'pg94-sticky-end');
    await p._ctx.close();
    } catch (e) { out.err_PG9 = String(e).slice(0, 500); try { await p._ctx.close(); } catch (_) {} }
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
        result = subprocess.run([NODE, str(runner)], capture_output=True, text=True, timeout=600, env=env, cwd=tmp)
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
    assert "scan-ok" in r["b_ok"]["cls"] and r["b_ok"]["note"] == "z bločku" and r["b_ok"]["shadow"] == "none"   # page round 2 (PG3): an ok mark is calm, no ring on the field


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
    # button, list buttons ... "Ďalší"; page round 2 (PG1): the form is inert while only the list is shown, so Tab never enters it
    assert "#scan_next" in seq or "#scan_btn" in seq, seq
    for banned in ("text:r_date", "cal:r_date", "#r_liters", "#r_price", "#r_city", "#r_foreign", "#r_odo", "#r_save", "#r_vehicle"):
        assert banned not in seq, (banned, seq)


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
    assert "scan-check" in u11["mark"]["cls"] and u11["mark"]["note"] == "z bločku – skontroluj"   # 0.9.2: the reason is a tooltip
    assert "Dátum z bločku nie je platný dátum." not in u11["notes"]   # and no visible bullet


# ---- page round 2 (PG1 to PG6, after the real-browser run of the owner) ----
@needs_browser
def test_pg_no_runner_error(r):
    assert "err_PG" not in r, r.get("err_PG")


@needs_browser
def test_pg1_a_double_click_on_save_and_a_stray_click_never_tick_the_next_row(r):
    assert r["pg1_list"]["tick"] is False and r["pg1_list"]["inert"] is True
    assert r["pg1_next"] == {"tick": False, "note": False, "saved": 1}
    assert r["pg1_tab_into_form"] is False


@needs_browser
def test_pg2_a_refused_save_keeps_every_scan_mark_and_editing_one_field_clears_only_that_one(r):
    e = r["pg2_empty_date"]
    assert e["after"] == e["before"] and e["error"] == "Vyber dátum tankovania." and e["liters"] is True
    s = r["pg2_server"]
    assert s["liters"] is True and s["price"] is True and s["sticky"] == "" and s["real"] == "2026-12-05"
    assert r["pg2_edit_one"] == {"dropped": 1, "liters": False, "price": True}
    assert r["pg2_pick_before"] is True and r["pg2_pick_after"] is False


@needs_browser
def test_pg3_a_value_read_without_doubt_is_calm_and_check_stays_amber(r):
    ok, check = r["pg3_ok"], r["pg3_check"]
    assert ok["note"] == "z bločku" and ok["note_color_warn"] is False and ok["note_bg_warn"] is False and ok["note_color_muted"] is True
    assert ok["shadow"] == "none" and ok["calmClass"] is True and ok["banner_bg_warn"] is False and ok["banner_color_warn"] is False
    assert ok["text"] == "Porovnaj hodnoty s bločkom."
    assert check["calmClass"] is False and check["banner_bg_warn"] is True and check["banner_color_warn"] is True
    assert check["note_color_warn"] is True and check["shadow"] != "none"


@needs_browser
def test_pg4_the_odometer_typed_before_the_scan_stays_on_the_first_row_only(r):
    assert (r["pg4_first"], r["pg4_list"], r["pg4_second"], r["pg4_single"]) == ("4321", "", "", "4321")


@needs_browser
def test_pg5_the_calendar_leaves_with_escape_dialog_and_scan_and_follows_a_script(r):
    assert r["pg5_esc"] == {"pop": False, "days": 0, "dialog": True}
    assert r["pg5_script"]["sel"] == "2026-11-05" and "11" in r["pg5_script"]["title"] or "novem" in r["pg5_script"]["title"].lower()
    assert r["pg5_close"] is False and r["pg5_scan"] is False


@needs_browser
def test_pg6_focus_in_the_date_field_save_in_reach_hint_and_today_colour(r):
    assert r["pg6e"]["inDate"] is True
    assert r["pg6i"]["disabled"] is False and r["pg6i"]["bottom"] <= r["pg6i"]["h"] and r["pg6i"]["top"] >= 0
    assert r["pg6h"] and r["pg6h"]["day"] == r["pg6h"]["text"]
    assert r["pg6f"] == {"text": "Najprv vyber bloček zo zoznamu.", "shown": True, "disabled": True}


# ---- page round 3 (PG7) ----
@needs_browser
def test_pg7_no_runner_error(r):
    assert "err_PG7" not in r, r.get("err_PG7")


@needs_browser
def test_pg7_1_after_closing_the_list_the_form_is_live_and_a_manual_entry_saves(r):
    for way in ("button", "esc", "reset"):
        assert r["pg7_list_" + way]["inert"] is True and r["pg7_list_" + way]["hintHidden"] is False
        assert r["pg7_list_" + way]["opacity"] == "0.5"     # PG7-2: the resting form is dimmed
        after = r["pg7_" + way]
        assert (after["open"], after["inert"], after["hintHidden"], after["saveOff"], after["opacity"]) == (True, False, True, False, "1"), (way, after)
        m = r["pg7_" + way + "_manual"]
        assert m["n"] == 1 and m["body"]["liters"] == 12.5 and m["body"]["total_price_eur"] == 20.4 and m["body"]["refuel_date"] == "2026-12-05" and not m["body"].get("is_foreign"), (way, m)


@needs_browser
def test_pg7_4_the_sticky_save_button_stays_inside_the_card_and_hides_no_field(r):
    for name, g in r["pg7_sticky"].items():
        assert g["saveInside"] is True, (name, g)
    assert r["pg7_sticky"]["end"]["odoClear"] is True


# ---- page round 4 (PG8) ----
@needs_browser
def test_pg8_no_runner_error(r):
    assert "err_PG8" not in r, r.get("err_PG8")


@needs_browser
def test_pg8_1_a_save_commits_the_typed_date_or_refuses(r):
    w = r["pg81_writes"]
    assert ["POST", "/holidays", "2026-12-20", None] in w
    assert ["POST", "/trips", "2026-12-20", "2026-12-22"] in w
    assert r["pg81_refuel_saved"] == "2026-12-20"
    assert any(x[1] == "/refuels/1" and x[2] == "2026-12-21" for x in w), w
    assert any(x[1] == "/trips/5" and x[2] == "2026-12-21" and x[3] == "2026-12-23" for x in w), w
    assert r["pg81_garbage_edit"] == {"sent": 0, "bad": True, "real": ""}
    g = r["pg81_garbage_create"]
    assert g["sent"] == 0 and g["holiday"] is True and g["tripTo"] is True and g["refuel"] is True and g["err"] is True
    assert r["pg81_holder_follows"] == "2026-12-20" and r["pg81_typed_saved"] == "2026-12-20"


@needs_browser
def test_pg8_2_the_focus_trap_ignores_the_resting_form(r):
    assert r["pg82"] == {"fwdOut": 0, "fwdInert": 0, "backOut": 0, "backInert": 0}


@needs_browser
def test_pg8_3_the_focused_field_is_never_under_the_sticky_save_button(r):
    for key in ("pg83_idle", "pg83_scan"):
        for step in r[key]:
            assert step["cover"] == 0, (key, step)
    f = r["pg83_foreign"]
    assert f["id"] == "r_foreign" and f["cover"] == 0 and f["note"] is True and f["noteCover"] == 0, f


@needs_browser
def test_pg8_4_list_only_has_no_save_button_the_hint_is_in_view_and_rows_are_free(r):
    l = r["pg84_list"]
    assert l["saveDisplay"] == "none" and l["hintInView"] is True and l["covered"] == 0 and l["rows"] == 7
    assert r["pg84_row"] != {"saveDisplay": "none", "hintHidden": False} and r["pg84_row"]["saveDisplay"] != "none" and r["pg84_row"]["hintHidden"] is True


@needs_browser
def test_pg8_5_the_readout_is_in_view_after_a_scan_and_after_opening_a_row(r):
    for key in ("pg85_single", "pg85_row"):
        d = r[key]
        assert 0 <= d["top"] < d["h"] - 100 and d["scrollTop"] <= 5, (key, d)
    assert r["pg85_single"]["focus"] is True


@needs_browser
def test_pg8_8_the_save_sentence_is_on_the_screen_once(r):
    assert r["pg88b"] == 1


@needs_browser
def test_pg8_9_after_a_busy_answer_the_focus_returns_to_the_scan_button(r):
    assert r["pg89_during"]["inDialog"] is True and r["pg89_during"]["btnDisabled"] is True
    assert r["pg89_after"]["active"] == "scan_btn", r["pg89_after"]


@needs_browser
def test_pg8_10_one_click_lands_and_the_calendar_leaves_with_focus_esc_and_the_question(r):
    assert r["pg810a"] == 1
    assert r["pg810b"][-1] is False
    assert r["pg810c"] == [False, True]
    assert r["pg810d"] == [False, True]


@needs_browser
def test_pg8_11_a_double_click_on_check_skips_nothing(r):
    for states in r["pg811"]:
        assert "skipped" not in states, r["pg811"]


# ---- page round 5 (PG9) ----
@needs_browser
def test_pg9_no_runner_error(r):
    assert "err_PG9" not in r, r.get("err_PG9")


@needs_browser
def test_pg9_1_a_double_click_or_tap_on_the_button_that_opened_a_row_saves_and_skips_nothing(r):
    if "pg91" not in r:
        pytest.skip("phone layout only")
    trials = [t for t in r["pg91"] if "gap" in t]
    assert len(trials) == 24
    for t in trials:
        assert t["saved"] == 0 and t["skipped"] == 0 and t["question"] is False and t["open"] >= 0, t
    assert [t["deliberate"] for t in r["pg91"] if "deliberate" in t] == [1, 1]


@needs_browser
def test_pg9_2_the_top_of_the_list_is_in_view_after_a_scan_a_save_a_skip_and_back(r):
    if "pg92" not in r:
        pytest.skip("phone layout only")
    assert len(r["pg92"]) == 8
    for t in r["pg92"]:
        assert t["scrollTop"] <= 5 and t["hint"] and t["summary"] and t["row1"], t
        assert t["focus"] not in ("BODY", "TEXTAREA"), t


@needs_browser
def test_pg9_3_the_sticky_red_line_covers_no_field(r):
    for g in r["pg93"]:
        assert g["refused"]["lineH"] > 0 and g["refused"]["covered"] == 0, g
        assert g["lineShown"] is True and g["worst"] == 0, g


@needs_browser
def test_pg9_4_the_disabled_sticky_save_button_is_opaque(r):
    d = r["pg94"]
    assert d["disabled"] is True and d["opacity"] == "1" and not d["bg"].startswith("rgba(") and d["bg"] != "transparent", d
