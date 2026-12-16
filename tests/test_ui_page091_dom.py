"""0.9.1 page: compact date field, compact form dialogs and four small fixes, the REAL page in headless Chromium (own temporary profile, nothing visible)
against the stdlib fake server of test_ui_integrate090_server.py (synthetic data only). Needs U431_CHROMIUM and U431_PLAYWRIGHT, otherwise skipped.
Set PAGE091_INDEX to another index.html (for example the one of v0.9.0) to see which assertions fail there (red-first evidence)."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

import test_ui_integrate090_server as fake
from test_ui_integrate090_server import FakeServer, receipt_png
from ui_helpers import INDEX_HTML, NODE

CHROMIUM = os.environ.get("U431_CHROMIUM", "")
PLAYWRIGHT = os.environ.get("U431_PLAYWRIGHT", "")
needs_browser = pytest.mark.skipif(not (NODE and CHROMIUM and PLAYWRIGHT and Path(CHROMIUM).exists() and Path(PLAYWRIGHT).exists()), reason="U431_CHROMIUM / U431_PLAYWRIGHT not set (headless Chromium + playwright-core)")
if os.environ.get("PAGE091_INDEX"):
    fake.INDEX = Path(os.environ["PAGE091_INDEX"])

RUNNER = r"""
const { chromium } = require(process.env.PW);
const fs = require('fs');
const URL_ = process.env.URL_;
const COMBOS = JSON.parse(process.env.COMBOS);
const SHOTS = process.env.SHOTS || '';
const PNG = fs.readFileSync(process.env.RECEIPT);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ctl = async q => (await fetch(URL_ + '/__ctl?' + q)).json();

// geometry of one date unit (visible text field + calendar button + hint line) and of what follows it
const DATE_GEOM = id => {
  const real = document.getElementById(id), wrap = real.previousElementSibling;
  const t = wrap.querySelector('.u431-text').getBoundingClientRect(), b = wrap.querySelector('.u431-open').getBoundingClientRect(), h = wrap.querySelector('.u431-hint').getBoundingClientRect();
  const label = document.querySelector('label[for="' + id + '"]');
  const l = label ? label.getBoundingClientRect() : null;
  let nxt = wrap.nextElementSibling; while (nxt && (nxt.classList.contains('u431-real') || getComputedStyle(nxt).position === 'absolute')) nxt = nxt.nextElementSibling;
  const n = nxt ? nxt.getBoundingClientRect() : null;
  const parent = wrap.parentElement.getBoundingClientRect();
  return { textL: t.left, textR: t.right, textW: t.width, textH: t.height, textB: t.bottom, btnL: b.left, btnR: b.right, btnW: b.width, btnH: b.height, btnT: b.top, btnB: b.bottom, textT: t.top, btnCy: (b.top + b.bottom) / 2, textCy: (t.top + t.bottom) / 2, hintH: h.height, hintT: h.top, labelL: l ? l.left : null, nextTop: n ? n.top : null, gapToNext: n ? n.top - t.bottom : null, parentW: parent.width };
};

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM, headless: true });
  const results = {};
  for (const [width, theme, height, touch] of COMBOS) {
    const key = [theme, width, height, touch ? 'touch' : 'mouse'].join('-');
    const out = (results[key] = {});
    const errors = [];
    async function open(scanOn = true, opts = {}) {
      await ctl('refuse=0&scan=' + (scanOn ? 'on' : 'off') + '&scenario=one');
      const ctx = await browser.newContext({ viewport: { width, height }, hasTouch: touch, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on('pageerror', e => errors.push(String(e)));
      await page.goto(URL_ + '/ui');
      await page.waitForFunction(() => typeof guideCtx !== 'undefined' && guideCtx.planId !== null, null, { timeout: 15000 });
      await page.evaluate(t => document.body.setAttribute('data-theme', t), theme);
      page._ctx = ctx;
      return page;
    }
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: SHOTS + '/' + key + '-' + name + '.png' }); };
    const openDialog = async (page, fn = 'openAddRefuel') => { await page.evaluate(f => window[f] ? window[f]() : eval(f + '()'), fn); await sleep(150); };
    const scanOf = async (page, scenario) => {
      await ctl('scenario=' + scenario);
      const before = (await ctl('x=1')).scan_calls;
      await page.setInputFiles('#scan_file', { name: 'r.png', mimeType: 'image/png', buffer: PNG });
      await sleep(200);
      await page.evaluate(() => { const y = document.getElementById('scan_replace_yes'); if (y && !document.getElementById('scan_confirm').hidden) y.click(); });
      for (let i = 0; i < 60 && (await ctl('x=1')).scan_calls <= before; i++) await sleep(100);
      await page.waitForFunction(() => !!document.getElementById('scan_summary') || !!document.getElementById('scan_readout'), null, { timeout: 15000 });
      await sleep(350);
    };
    const rowButton = async (page, n) => { await page.evaluate(i => document.querySelectorAll('#scan_table tbody button')[i].click(), n); await sleep(450); };
    const backToList = async page => { await page.evaluate(() => document.getElementById('scan_back').click()); await sleep(150); };
    const refuseSave = async (page, status) => {    // the server refuses the save of the open row: its red line is shown
      await ctl('refuse=' + status);
      await page.evaluate(() => document.getElementById('r_save').click());
      await page.waitForFunction(() => document.getElementById('modal_refuel_msg').getAttribute('data-origin') === 'server', null, { timeout: 8000 });
      await ctl('refuse=0');
    };
    const refusal = page => page.evaluate(() => { const l = document.getElementById('modal_refuel_msg'); return { text: l.textContent, error: l.classList.contains('error'), origin: l.getAttribute('data-origin') }; });
    const cardInfo = page => page.evaluate(() => { const c = document.querySelector('.modal.open .modal-card'); const cs = [...c.querySelectorAll('input, select')].filter(e => { const r = e.getBoundingClientRect(); return r.height > 5 && !['checkbox', 'file', 'radio'].includes(e.type) && e.type !== 'hidden'; }); const r = c.getBoundingClientRect(); return { w: r.width, h: r.height, scrolls: c.scrollHeight > c.clientHeight + 1, left: r.left, right: r.right, vw: innerWidth, heights: cs.map(e => Math.round(e.getBoundingClientRect().height * 10) / 10), fonts: [...new Set(cs.map(e => parseFloat(getComputedStyle(e).fontSize)))], coarse: matchMedia('(pointer: coarse)').matches }; });

    // ---- A: the date unit and the gap, in the refuel dialog (scan off: the plain old dialog) and in the trip dialog ----
    let p = await open(false);
    await openDialog(p);
    out.refuel_card = await cardInfo(p);
    out.refuel_date = await p.evaluate(DATE_GEOM, 'r_date');
    await shot(p, 'refuel-manual');
    // the hint appears on blur: nothing moves, the next control stays where it was aimed
    const before = await p.evaluate(() => { const l = document.getElementById('r_liters').previousElementSibling.getBoundingClientRect(); const s = document.getElementById('r_save').getBoundingClientRect(); const o = document.getElementById('r_date').previousElementSibling.querySelector('.u431-open').getBoundingClientRect(); return { liters: l.top, save: s.top, open: o.top }; });
    await p.evaluate(() => document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').focus());
    await p.keyboard.type('abc');
    await p.keyboard.press('Tab');
    await sleep(120);
    out.refuel_hint = await p.evaluate(() => { const h = document.getElementById('u431h_r_date'); const r = h.getBoundingClientRect(); const cs = getComputedStyle(h); return { hidden: h.hidden, visibility: cs.visibility, text: h.textContent, h: r.height, font: parseFloat(cs.fontSize), w: r.width }; });
    const after = await p.evaluate(() => { const l = document.getElementById('r_liters').previousElementSibling.getBoundingClientRect(); const s = document.getElementById('r_save').getBoundingClientRect(); const o = document.getElementById('r_date').previousElementSibling.querySelector('.u431-open').getBoundingClientRect(); return { liters: l.top, save: s.top, open: o.top }; });
    out.refuel_shift = { liters: after.liters - before.liters, save: after.save - before.save, open: after.open - before.open };
    await shot(p, 'refuel-hint');
    await p._ctx.close();

    p = await open(false);
    await openDialog(p, 'openAddTrip');
    out.trip_card = await cardInfo(p);
    out.trip_date = await p.evaluate(DATE_GEOM, 't_date');
    out.trip_date_to = await p.evaluate(DATE_GEOM, 't_date_to');
    await shot(p, 'trip');
    await p._ctx.close();

    // holidays (settings card, not a dialog) and the edit dialog of a refuel
    p = await open(false);
    await p.evaluate(() => { const panel = document.getElementById('holiday_date').closest('.tab-panel'); document.querySelectorAll('.tab-panel').forEach(x => x.classList.remove('active')); if (panel) panel.classList.add('active'); });
    await sleep(100);
    out.holiday_date = await p.evaluate(DATE_GEOM, 'holiday_date');
    await p._ctx.close();

    // the edit dialogs (their fields are generated by the page): the same unit
    p = await open(false);
    await p.evaluate(async () => { list_mid_refuels.value = '7'; await loadRefuelsByMonth(); await editRefuel(1); }); await sleep(300);
    out.edit_refuel_date = await p.evaluate(DATE_GEOM, 'edit_refuel_date');
    out.edit_refuel_card = await cardInfo(p);
    await p.evaluate(() => closeFormModal()); await sleep(100);
    await p.evaluate(() => editTrip(5, { id: 5, month_plan_id: 7, trip_date: '2026-12-02', trip_end_date: '2026-12-03', start_address: 'A', end_address: 'B', distance_km: 10, note: '' })); await sleep(300);
    out.edit_trip_date = await p.evaluate(DATE_GEOM, 'edit_trip_date');
    out.edit_trip_date_to = await p.evaluate(DATE_GEOM, 'edit_trip_date_to');
    out.edit_trip_card = await cardInfo(p);
    await p._ctx.close();

    // the list of scanned receipts (the card is no longer in the wide scan layout): the table fits and every button is reachable
    p = await open(true);
    await openDialog(p);
    await scanOf(p, 'seven');
    out.scan_list = await p.evaluate(() => { const box = document.getElementById('scan_table_box'), card = document.querySelector('#modal_refuel .modal-card'); const c = card.getBoundingClientRect(); const btns = [...document.querySelectorAll('#scan_table tbody button')].map(b => { const r = b.getBoundingClientRect(); return r.left >= c.left - 1 && r.right <= c.right + 1; }); return { boxScrollW: box.scrollWidth, boxClientW: box.clientWidth, cardScrollW: card.scrollWidth, cardClientW: card.clientWidth, cardW: c.width, buttonsInside: btns, n: btns.length, active: card.classList.contains('scan-active') }; });
    await shot(p, 'scan-list');
    await p._ctx.close();

    // ---- B: the other dialogs share the rhythm (user dialog, plan dialog) ----
    p = await open(false);
    out.others = {};
    for (const [name, call] of [['plan', () => openModalById('modal_plan')], ['user', () => openModalById('modal_user')]]) {
      await p.evaluate(call); await sleep(200);
      out.others[name] = await cardInfo(p);
      await p.evaluate(() => document.querySelector('.modal.open') && document.querySelector('.modal.open').classList.remove('open')); await sleep(50);
    }
    await p._ctx.close();

    // ---- C: first refusal does not cover the refused field (trip dialog, the card scrolled away from the field) ----
    out.refusals = [];
    for (const h of [height]) {
      p = await open(false);
      await openDialog(p, 'openAddTrip');
      for (const round of [1, 2]) {
        await p.evaluate(() => { const c = document.querySelector('#modal_trip .modal-card'); c.scrollTop = c.scrollHeight; document.getElementById('t_save').focus({ preventScroll: true }); });
        await sleep(100);
        await p.evaluate(() => document.getElementById('t_save').click());
        await sleep(350);
        out.refusals.push({ round, ...(await p.evaluate(() => { const line = document.getElementById('modal_trip_msg').getBoundingClientRect(); const t = document.getElementById('t_date').previousElementSibling.querySelector('.u431-text').getBoundingClientRect(); const a = document.activeElement; return { lineH: line.height, covered: Math.max(0, Math.min(t.bottom, line.bottom) - Math.max(t.top, line.top)), focusIsDate: a === document.getElementById('t_date').previousElementSibling.querySelector('.u431-text'), scrollTop: document.querySelector('#modal_trip .modal-card').scrollTop }; })) });
        await p.evaluate(() => { const c = document.querySelector('#modal_trip .modal-card'); c.scrollTop = c.scrollHeight; });
      }
      await p._ctx.close();
      // the scanned refuel dialog: a row without a date, the save is refused, the field must be in view below the line
      p = await open(true);
      await openDialog(p);
      await scanOf(p, 'nodate');
      await rowButton(p, 0);
      await p.evaluate(() => { const c = document.querySelector('#modal_refuel .modal-card'); c.scrollTop = c.scrollHeight; document.getElementById('r_odo').focus({ preventScroll: true }); });
      await sleep(100);
      await p.evaluate(() => document.getElementById('r_save').click());
      await sleep(400);
      out.refusals.push({ round: 'scan', ...(await p.evaluate(() => { const line = document.getElementById('modal_refuel_msg').getBoundingClientRect(); const t = document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').getBoundingClientRect(); return { lineH: line.height, covered: Math.max(0, Math.min(t.bottom, line.bottom) - Math.max(t.top, line.top)), focusIsDate: document.activeElement === document.getElementById('r_date').previousElementSibling.querySelector('.u431-text') }; })) });
      await p._ctx.close();
    }

    // ---- D: a server red line outlives nothing it was about ----
    out.server = {};
    p = await open(true);
    await openDialog(p);
    await scanOf(p, 'seven');
    await rowButton(p, 0);
    await refuseSave(p, 404);
    out.server.shown = await refusal(p);
    // unrelated events: a typed city, a tick, the odometer
    await p.fill('#r_city', 'Zvolen'); await p.fill('#r_odo', '12345'); await p.evaluate(() => { document.getElementById('r_foreign').click(); });
    await sleep(100);
    out.server.survives = await refusal(p);
    await backToList(p);
    out.server.afterList = await refusal(p);
    await rowButton(p, 0);
    await refuseSave(p, 400);
    await backToList(p);
    await rowButton(p, 1);
    out.server.afterOtherRow = await refusal(p);
    await refuseSave(p, 400);
    await p.evaluate(() => { document.getElementById('r_vehicle').dispatchEvent(new Event('change', { bubbles: true })); });
    out.server.afterVehicle = await refusal(p);
    await refuseSave(p, 404);
    await p.evaluate(() => document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').focus());
    await p.keyboard.press('ControlOrMeta+A'); await p.keyboard.type('5.12.2026');
    out.server.afterDate = await refusal(p);
    await refuseSave(p, 404);
    await backToList(p);
    await scanOf(p, 'one');
    out.server.afterNewScan = await refusal(p);
    // a new scan that starts while the row of the old one shows the refusal
    await refuseSave(p, 404).catch(() => {});
    await p._ctx.close();

    // ---- E: a double click on "Skontrolovať" / "Ďalší" keeps the focus in the opened row and saves/skips nothing ----
    out.dbl = [];
    p = await open(true);
    await openDialog(p);
    await scanOf(p, 'seven');
    for (const what of ['row0', 'next', 'row2', 'next']) {
      await p.evaluate(w => { const sel = w === 'next' ? '#scan_next' : '#scan_table tbody tr:nth-child(' + (Number(w.slice(3)) + 1) + ') button'; document.querySelector(sel).scrollIntoView({ block: 'center' }); }, what);
      const b = await p.evaluate(w => { const sel = w === 'next' ? '#scan_next' : '#scan_table tbody tr:nth-child(' + (Number(w.slice(3)) + 1) + ') button'; const r = document.querySelector(sel).getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; }, what);
      await p.mouse.dblclick(b.x, b.y);
      await sleep(700);
      out.dbl.push({ what, ...(await p.evaluate(() => { const a = document.activeElement; const ctl = document.getElementById('r_date').previousElementSibling.querySelector('.u431-text'); return { tag: a.tagName + (a.id ? '#' + a.id : ''), inDate: a === ctl, inCard: !!(a.closest && a.closest('#modal_refuel .modal-card')), states: scan.rows.map(r => r.state).join(','), saved: 0 }; })), saved: (await ctl('x=1')).saved });
      await backToList(p);
    }
    await p._ctx.close();

    // ---- F: a click into the visible date text selects its text; a second click places the caret; typing replaces ----
    out.sel = {};
    p = await open(true);
    await openDialog(p);
    await scanOf(p, 'one');
    const textBox = () => p.evaluate(() => { const t = document.getElementById('r_date').previousElementSibling.querySelector('.u431-text'); const r = t.getBoundingClientRect(); return { x: r.x, y: r.y + r.height / 2, w: r.width }; });
    const selOf = () => p.evaluate(() => { const t = document.getElementById('r_date').previousElementSibling.querySelector('.u431-text'); return { s: t.selectionStart, e: t.selectionEnd, v: t.value, focus: document.activeElement === t }; });
    await sleep(600);                                  // the 400 ms guard of a freshly opened row is over
    await p.evaluate(() => { document.getElementById('r_foreign').focus({ preventScroll: true }); document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').scrollIntoView({ block: 'center' }); });
    await sleep(100);
    let tb = await textBox();
    await p.mouse.click(tb.x + 20, tb.y);
    await sleep(80);
    out.sel.click = { ...(await selOf()), hit: await p.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y); return e ? e.tagName + '.' + e.className + '#' + e.id : null; }, [tb.x + 20, tb.y]), settling: await p.evaluate(() => document.querySelector('#modal_refuel .modal-card').className) };
    await p.keyboard.type('4.11.2026');
    await sleep(50);
    out.sel.typed = await selOf();
    out.sel.real = await p.evaluate(() => document.getElementById('r_date').value);
    await p.evaluate(() => document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').scrollIntoView({ block: 'center' })); await sleep(100);
    tb = await textBox();
    await p.mouse.click(tb.x + 20, tb.y);          // a second click inside the focused field: a caret, not a selection
    await sleep(80);
    out.sel.second = await selOf();
    await p.keyboard.press('Tab'); await p.keyboard.press('Shift+Tab');
    await sleep(80);
    out.sel.tab = await selOf();
    // a click on the calendar button still opens the calendar and nothing is selected by it
    await p.evaluate(() => document.getElementById('r_foreign').focus());
    await p.evaluate(() => document.getElementById('r_date').previousElementSibling.querySelector('.u431-open').click());
    await sleep(150);
    out.sel.popup = await p.evaluate(() => { const pop = document.querySelector('.u431-pop'); return !!pop && !pop.hidden; });
    await shot(p, 'scan-row');
    await p._ctx.close();
    // ---- G: the same by a finger (touch window only): one tap selects the text, a double tap on "Skontrolovať" keeps the focus in the row ----
    if (touch) {
      out.tap = {};
      p = await open(true);
      await openDialog(p);
      await scanOf(p, 'one');
      await sleep(600);
      await p.evaluate(() => { document.getElementById('r_foreign').focus({ preventScroll: true }); document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').scrollIntoView({ block: 'center' }); }); await sleep(100);
      let t2 = await textBox();
      await p.touchscreen.tap(t2.x + 20, t2.y); await sleep(150);
      out.tap.select = await selOf();
      await p._ctx.close();
      out.tap.dbl = [];
      p = await open(true);
      await openDialog(p);
      await scanOf(p, 'seven');
      for (const what of ['row0', 'next']) {
        const sel = w => w === 'next' ? '#scan_next' : '#scan_table tbody tr:nth-child(1) button';
        await p.evaluate(s => document.querySelector(s).scrollIntoView({ block: 'center' }), sel(what));
        const b = await p.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; }, sel(what));
        await p.touchscreen.tap(b.x, b.y); await sleep(90); await p.touchscreen.tap(b.x, b.y);
        await sleep(700);
        out.tap.dbl.push({ what, ...(await p.evaluate(() => { const a = document.activeElement; return { inDate: a === document.getElementById('r_date').previousElementSibling.querySelector('.u431-text'), inCard: !!(a.closest && a.closest('#modal_refuel .modal-card')), states: scan.rows.map(r => r.state).join(',') }; })), saved: (await ctl('x=1')).saved });
        await backToList(p);
      }
      await p._ctx.close();
    }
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
        result = subprocess.run([NODE, str(runner)], capture_output=True, text=True, timeout=900, env=env, cwd=tmp)
    line = next((l for l in result.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, result.stdout[-2000:] + result.stderr[-2000:]
    data = json.loads(line[6:])
    assert "fatal" not in data, data["fatal"]
    return data


# (width, theme, height, touch)
COMBOS = [(1440, "light", 900, False), (1024, "dark", 700, False), (744, "light", 900, False), (390, "dark", 800, True)]


@pytest.fixture(scope="module")
def runs():
    return run_combos([list(c) for c in COMBOS], os.environ.get("PAGE091_SHOTS", ""))


@pytest.fixture(params=["-".join([t, str(w), str(h), "touch" if tc else "mouse"]) for (w, t, h, tc) in COMBOS])
def r(request, runs):
    return runs[request.param]


def is_touch(r):
    return r["refuel_card"]["coarse"]


SEVEN = ("holiday_date", "trip_date", "trip_date_to", "refuel_date", "edit_trip_date", "edit_trip_date_to", "edit_refuel_date")   # holiday_date, t_date, t_date_to, r_date, edit_trip_date, edit_trip_date_to, edit_refuel_date


# ---- static: all seven calendar fields exist and share ONE compact unit ----
def test_all_seven_calendar_fields_are_still_in_the_page():
    html = INDEX_HTML.read_text(encoding="utf-8")
    for field in ("holiday_date", "t_date", "t_date_to", "r_date"):
        assert f'id="{field}" type="date"' in html, field
    for field in ("edit_trip_date", "edit_trip_date_to", "edit_refuel_date"):
        assert field in html, field


# ---- 1: the date unit ----
@needs_browser
def test_no_script_errors(r):
    assert r["errors"] == []


@needs_browser
def test_the_calendar_button_sits_directly_at_the_date_text_of_every_date_field(r):
    for key in SEVEN:
        g = r[key]
        assert g["btnR"] <= g["textR"] + 1.5 and g["btnL"] >= g["textR"] - 64 and g["btnL"] > g["textL"] + 60, (key, g)   # the button is the right end of the text field, and that end is close to the text
        assert g["textW"] <= 230, (key, g)                                              # a unit for 03.12.2026 plus the button, not the full width of the form
        assert g["textW"] >= 130, (key, g)                                                           # and still wide enough for a typed date
        assert g["labelL"] is None or abs(g["labelL"] - g["textL"]) <= 1, (key, g)                  # left aligned like its label
    wide = r["refuel_date"]
    assert wide["parentW"] > 250 or wide["textW"] <= wide["parentW"] + 1
    if r["refuel_card"]["vw"] >= 640:
        assert wide["textW"] < wide["parentW"] * 0.6, wide                                          # not stretched over the dialog


@needs_browser
def test_touch_targets_stay_big_enough_and_the_button_is_as_tall_as_the_field_not_taller(r):
    for key in SEVEN:
        g = r[key]
        assert g["btnH"] <= g["textH"] + 0.5, (key, g)                                               # the hint line below the field is not part of the button
        assert abs(g["btnCy"] - g["textCy"]) <= 1, (key, g)                                          # the icon stands on the line of the text
        assert g["btnH"] >= (44 if is_touch(r) else 36) - 0.6 and g["btnW"] >= (44 if is_touch(r) else 36) - 0.6, (key, g)
        assert g["textH"] >= (44 if is_touch(r) else 40) - 0.6, (key, g)


# ---- 2: the gap under the date field ----
@needs_browser
def test_the_reserved_hint_line_is_small_and_nothing_moves_when_the_hint_shows(r):
    h = r["refuel_hint"]
    assert h["hidden"] is False and h["text"] == "Zadaj dátum ako 3.12.2026" and h["visibility"] == "visible"
    assert h["h"] <= 16.5 and h["font"] <= 13, h
    assert r["refuel_shift"] == {"liters": 0, "save": 0, "open": 0}, r["refuel_shift"]
    for key in ("refuel_date", "trip_date", "holiday_date", "edit_refuel_date"):
        gap = r[key]["gapToNext"]
        if gap is not None:
            assert gap <= 20, (key, gap)                                                             # 0.9.0 left 35.6 px here (0.8.0: 12 px)


# ---- 3: compact dialogs ----
@needs_browser
def test_a_single_column_dialog_is_no_wider_than_it_needs_and_centred(r):
    for key in ("refuel_card", "trip_card"):
        c = r[key]
        if c["vw"] >= 640:
            assert c["w"] <= 600.5, (key, c)
            assert abs((c["left"] + c["right"]) / 2 - c["vw"] / 2) <= 1.5, (key, c)
        else:
            assert c["w"] >= c["vw"] - 60, (key, c)                                                  # a phone keeps its full width


@needs_browser
def test_field_heights_follow_the_pointer_and_phones_keep_16px(r):
    expected = 44 if is_touch(r) else 40
    for key in ("refuel_card", "trip_card", "edit_refuel_card", "edit_trip_card"):
        c = r[key]
        assert c["heights"] and all(abs(h - expected) <= 0.6 for h in c["heights"]), (key, c["heights"])
        assert min(c["fonts"]) >= 16, (key, c["fonts"])
    for name, c in r["others"].items():
        assert all(abs(h - expected) <= 0.6 for h in c["heights"] if h > 0), (name, c["heights"])


@needs_browser
def test_the_manual_refuel_dialog_fits_a_1024x700_window_without_scrolling(r):
    c = r["refuel_card"]
    if c["vw"] == 1024:
        assert c["scrolls"] is False and c["h"] <= 700 - 48 + 0.5, c


@needs_browser
def test_the_refuel_dialog_is_smaller_than_in_090(r):
    c = r["refuel_card"]
    assert c["h"] <= (665 if is_touch(r) else 640), c                                                # 0.9.0: 701 px (touch 709)


# ---- 4a: first refusal ----
@needs_browser
def test_4a_a_refused_save_never_leaves_the_refused_field_under_the_red_line(r):
    for t in r["refusals"]:
        assert t["lineH"] > 0 and t["covered"] == 0 and t["focusIsDate"] is True, t


# ---- 4b: the red line of the server ----
@needs_browser
def test_4b_a_server_red_line_goes_with_the_row_the_list_a_new_scan_and_the_field_it_was_about(r):
    s = r["server"]
    assert s["shown"]["error"] and s["shown"]["origin"] == "server" and s["shown"]["text"]
    assert s["survives"]["error"] and s["survives"]["origin"] == "server", s["survives"]                  # unrelated events leave it
    for k in ("afterList", "afterOtherRow", "afterVehicle", "afterDate", "afterNewScan"):
        assert s[k]["text"] == "" and not s[k]["error"] and s[k]["origin"] is None, (k, s[k])


# ---- 4c: double click ----
@needs_browser
def test_4c_a_double_click_on_check_or_next_keeps_the_focus_in_the_row_and_saves_nothing(r):
    for d in r["dbl"]:
        assert d["inCard"] is True and d["inDate"] is True, d
        assert "saved" not in d["states"].split(",") and "skipped" not in d["states"].split(","), d
        assert d["saved"] == 0, d


# ---- 4d: select the text ----
@needs_browser
def test_4d_a_click_into_the_date_text_selects_it_and_a_new_date_replaces_the_old_one(r):
    s = r["sel"]
    assert s["click"]["focus"] and s["click"]["v"] == "03.12.2026" and (s["click"]["s"], s["click"]["e"]) == (0, 10), json.dumps(s["click"])
    assert s["typed"]["v"] == "4.11.2026" and r["sel"]["real"] == "2026-11-04", s["typed"]
    assert s["second"]["s"] == s["second"]["e"], s["second"]                                          # the second click only places the caret
    assert (s["tab"]["s"], s["tab"]["e"]) == (0, len(s["tab"]["v"])), s["tab"]                        # Tab into the field selects too
    assert s["popup"] is True


# ---- the list of scanned receipts keeps working in the narrower card ----
@needs_browser
def test_the_scan_list_fits_the_card_and_every_check_button_is_reachable(r):
    g = r["scan_list"]
    assert g["n"] == 7 and all(g["buttonsInside"]), g
    assert g["boxScrollW"] <= g["boxClientW"] + 1, g                                                  # the table does not scroll sideways
    assert g["cardScrollW"] <= g["cardClientW"] + 1, g


# ---- by finger ----
@needs_browser
def test_4c_4d_by_finger_a_tap_selects_the_date_text_and_a_double_tap_keeps_the_focus_in_the_row(r):
    if "tap" not in r:
        pytest.skip("touch window only")
    t = r["tap"]
    assert t["select"]["focus"] and (t["select"]["s"], t["select"]["e"]) == (0, 10), t["select"]
    for d in t["dbl"]:
        assert d["inDate"] is True and d["inCard"] is True, d
        assert "saved" not in d["states"].split(",") and "skipped" not in d["states"].split(","), d
        assert d["saved"] == 0, d
