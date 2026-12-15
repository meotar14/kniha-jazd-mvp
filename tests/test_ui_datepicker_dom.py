"""0.9.0 date picker: the DOM behaviour in headless Chromium (own temporary profile, nothing visible).
The harness is built from the page itself: its <style>, the u431 region of the inline script, formatDateSk and the field-mark helpers.
Needs U431_CHROMIUM and U431_PLAYWRIGHT in the environment, otherwise skipped (value contract without a browser: test_ui_datepicker_dom_node.py)."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from ui_helpers import INDEX_HTML, NODE, extract_const, extract_function, inline_script

# Set U431_CHROMIUM (path of a Chromium/Chrome binary) and U431_PLAYWRIGHT (path of the playwright-core package) to run these;
# without them the tests are skipped and the node tests in test_ui_datepicker_dom_node.py cover the value contract.
CHROMIUM = os.environ.get("U431_CHROMIUM", "")
PLAYWRIGHT = os.environ.get("U431_PLAYWRIGHT", "")
needs_browser = pytest.mark.skipif(not (NODE and CHROMIUM and PLAYWRIGHT and Path(CHROMIUM).exists() and Path(PLAYWRIGHT).exists()), reason="U431_CHROMIUM / U431_PLAYWRIGHT not set (headless Chromium + playwright-core)")


def harness_html(theme: str = "light") -> str:
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = html[html.index("<style>") + 7 : html.index("</style>")]
    script = inline_script()
    region = script[script.index("/* u431:begin */") : script.index("/* u431:end */")]
    helpers = "\n".join([extract_function(script, "formatDateSk"), extract_function(script, "clearFieldMark"), extract_function(script, "clearFieldMarks"), extract_function(script, "markFieldError"), extract_const(script, "fieldState")])
    body = """
<div class="card" id="box">
  <div><label>Dátum</label><input id="a_date" type="date" onchange="window.__onchange = (window.__onchange || 0) + 1" /></div>
  <div><label>Rozsah</label><input id="b_date" type="date" min="2026-12-05" max="2026-12-20" /></div>
  <button id="after" type="button">po poli</button>
  <div id="later"></div>
  <div id="pair"><label>Vozidlo</label><select id="p_sel"></select><label>Prvý dátum</label><input id="p1_date" type="date" /><label>Druhý dátum</label><input id="p2_date" type="date" /></div>
</div>
<div style="position:fixed;bottom:8px;right:8px;width:260px"><label>Dolu</label><input id="low_date" type="date" /></div>
<div class="modal" id="m" role="dialog" aria-modal="true" aria-label="Okno"><div class="modal-card"><div><label>V okne</label><input id="m_date" type="date" /></div><button id="m_close" type="button">Zavrieť</button></div></div>
"""
    glue = """
window.__events = [];
window.__modalClosed = 0;
["input", "change"].forEach(t => document.addEventListener(t, e => { if (e.target.id) window.__events.push(t + ":" + e.target.id); }));
// the page's own dialog handler: Esc closes the open dialog
document.addEventListener("keydown", e => { if (e.key === "Escape" && document.getElementById("m").classList.contains("open")) { window.__modalClosed++; document.getElementById("m").classList.remove("open"); } });
"""
    return f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><style>{css}</style></head><body data-theme='{theme}'>{body}<script>{helpers}\n{region}\n/* u431:end */\n{glue}</script></body></html>"


RUNNER = r"""
const { chromium } = require(process.env.PW);
const fs = require('fs');
const out = {};
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM, headless: true });
  const html = fs.readFileSync(process.env.HARNESS, 'utf8');
  async function fresh(opts = {}) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ...opts });
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(String(e)));
    await page.setContent(html);
    page._errors = errors;
    return page;
  }
  const visible = page => page.evaluate(() => { const r = document.querySelector('.u431-pop'); return !!r && !r.hidden; });
  const active = page => page.evaluate(() => { const a = document.activeElement; return { id: a.id || '', cls: a.className || '', iso: a.dataset ? a.dataset.iso || '' : '', inPop: !!a.closest('.u431-pop'), isText: a.classList.contains('u431-text'), tag: a.tagName }; });
  const textOf = (page, id) => page.evaluate(i => document.getElementById(i).previousElementSibling.querySelector('.u431-text').value, id);
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  // 1. contract: programmatic value
  let p = await fresh();
  out.errors = p._errors;
  out.realType = await p.evaluate(() => document.getElementById('a_date').type);
  out.wrapped = await p.evaluate(() => ['a_date','b_date','low_date','m_date'].every(i => document.getElementById(i).previousElementSibling.classList.contains('u431-field')));
  out.initialText = await textOf(p, 'a_date');
  await p.evaluate(() => { document.getElementById('a_date').value = '2026-12-03'; });
  out.setText = await textOf(p, 'a_date');
  out.setValue = await p.evaluate(() => document.getElementById('a_date').value);
  out.setEvents = await p.evaluate(() => window.__events.slice());
  await p.evaluate(() => { document.getElementById('a_date').value = ''; });
  out.clearedText = await textOf(p, 'a_date');
  out.clearedValue = await p.evaluate(() => document.getElementById('a_date').value);
  out.hostile = await p.evaluate(() => { const a = document.getElementById('a_date'); a.value = '<img src=x onerror="window.__pwn=1">'; return { value: a.value, text: a.previousElementSibling.querySelector('.u431-text').value }; });
  await sleep(100);
  out.pwn = await p.evaluate(() => window.__pwn === undefined);
  // 2. typed entries
  out.typed = {};
  for (const [typed, ] of [['3.12.2026'], ['03.12.26'], ['3/12/2026'], ['3122026'], ['2026-12-03'], ['  3. 12. 2026 ']]) {
    await p.evaluate(() => { document.getElementById('a_date').value = ''; window.__events.length = 0; window.__onchange = 0; });
    const t = p.locator('#a_date').locator('xpath=preceding-sibling::span[1]//input');
    await t.fill(typed); await t.press('Tab');
    out.typed[typed] = await p.evaluate(() => { const a = document.getElementById('a_date'); const t = a.previousElementSibling.querySelector('.u431-text'); return { value: a.value, text: t.value, invalid: t.getAttribute('aria-invalid'), events: window.__events.slice(), onchange: window.__onchange }; });
  }
  out.invalid = {};
  for (const typed of ['31.2.2026', 'abc', '1.13.2026', '<b>x</b>']) {
    await p.evaluate(() => { document.getElementById('a_date').value = '2026-12-03'; });
    const t = p.locator('#a_date').locator('xpath=preceding-sibling::span[1]//input');
    await t.fill(typed); await t.press('Tab');
    out.invalid[typed] = await p.evaluate(() => { const a = document.getElementById('a_date'); const w = a.previousElementSibling; const t = w.querySelector('.u431-text'); const h = w.querySelector('.u431-hint'); return { value: a.value, invalid: t.getAttribute('aria-invalid'), cls: t.classList.contains('field-invalid'), hint: h.textContent, hintHidden: h.hidden, describedBy: t.getAttribute('aria-describedby'), hintHtml: h.innerHTML }; });
  }
  { // empty is valid; a later valid entry clears the hint
    const t = p.locator('#a_date').locator('xpath=preceding-sibling::span[1]//input');
    await t.fill('abc'); await t.press('Tab'); await t.fill(''); await t.press('Tab');
    out.emptyValid = await p.evaluate(() => { const a = document.getElementById('a_date'); const t = a.previousElementSibling.querySelector('.u431-text'); return { value: a.value, invalid: t.getAttribute('aria-invalid'), hintHidden: a.previousElementSibling.querySelector('.u431-hint').hidden }; });
  }
  // 15. disabled, label, marks
  await p.evaluate(() => { document.getElementById('a_date').disabled = true; });
  await sleep(50);
  out.disabled = await p.evaluate(() => { const w = document.getElementById('a_date').previousElementSibling; return [w.querySelector('.u431-text').disabled, w.querySelector('.u431-open').disabled]; });
  await p.evaluate(() => { document.getElementById('a_date').disabled = false; });
  await sleep(50);
  await p.click('label[for="a_date"]');
  out.labelFocus = (await active(p)).isText;
  out.labelName = await p.evaluate(() => { const t = document.getElementById('a_date').previousElementSibling.querySelector('.u431-text'); return document.getElementById(t.getAttribute('aria-labelledby')).textContent; });
  await p.evaluate(() => { document.getElementById('after').focus(); document.getElementById('a_date').focus(); });
  out.focusForward = (await active(p)).isText;
  out.marks = await p.evaluate(async () => {
    markFieldError('a_date', 'Vyber dátum.');
    await new Promise(r => setTimeout(r, 30));
    const a = document.getElementById('a_date'), t = a.previousElementSibling.querySelector('.u431-text');
    const mid = { cls: t.classList.contains('field-invalid'), aria: t.getAttribute('aria-invalid'), desc: t.getAttribute('aria-describedby'), noteAfter: a.nextElementSibling && a.nextElementSibling.id, noteVisible: a.nextElementSibling.getBoundingClientRect().height > 0 };
    clearFieldMarks();
    await new Promise(r => setTimeout(r, 30));
    return { mid, after: { cls: t.classList.contains('field-invalid'), aria: t.getAttribute('aria-invalid'), desc: t.getAttribute('aria-describedby') } };
  });
  out.pairLabels = await p.evaluate(() => ['p1_date', 'p2_date'].map(id => { const el = document.getElementById(id); const t = el.previousElementSibling.querySelector('.u431-text'); const l = document.getElementById(t.getAttribute('aria-labelledby')); return [l.textContent, l.htmlFor, id]; }));
  // 8. fields rendered later
  await p.evaluate(() => { document.getElementById('later').innerHTML = '<div><label>Neskôr</label><input id="late_date" type="date" value="2026-03-02" /></div>'; });
  await sleep(50);
  out.late = await p.evaluate(() => { const l = document.getElementById('late_date'); return { wrapped: l.previousElementSibling.classList.contains('u431-field'), text: l.previousElementSibling.querySelector('.u431-text').value, value: l.value }; });
  // 3-5. open, pick, month slide, min/max
  await p.evaluate(() => { document.getElementById('a_date').value = '2026-12-03'; });
  await p.click('#a_date ~ * >> nth=0').catch(() => {});
  await p.locator('#box .u431-open').first().click();
  out.open = await p.evaluate(() => { const r = document.querySelector('.u431-pop'); return { hidden: r.hidden, title: r.querySelector('.u431-hd b').textContent, role: r.getAttribute('role'), first: r.querySelector('.u431-wk').textContent, days: r.querySelectorAll('.u431-d').length, selected: r.querySelector('[aria-selected="true"]').textContent, today: [...r.querySelectorAll('[aria-current="date"]')].length, label3: r.querySelector('[data-iso="2026-12-03"]').getAttribute('aria-label'), prev: r.querySelector('.u431-nav').getAttribute('aria-label'), expanded: document.querySelector('#box .u431-open').getAttribute('aria-expanded'), grid: r.querySelector('.u431-g').getAttribute('aria-label') }; });
  out.openFocus = await active(p);
  await p.locator('.u431-pop .u431-nav').nth(1).click();
  out.slide = await p.evaluate(() => ({ cls: document.querySelector('.u431-g').className, title: document.querySelector('.u431-hd b').textContent, anim: getComputedStyle(document.querySelector('.u431-g')).animationName }));
  await p.locator('.u431-pop .u431-nav').nth(0).click();
  await p.locator('.u431-pop [data-iso="2026-12-10"]').click();
  out.pickedValue = await p.evaluate(() => document.getElementById('a_date').value);
  out.pickedText = await textOf(p, 'a_date');
  out.pickedEvents = await p.evaluate(() => window.__events.filter(e => e.endsWith(':a_date')).slice(-2));
  out.pickedOnchange = await p.evaluate(() => window.__onchange);
  await sleep(500);
  out.afterPick = { visible: await visible(p), focus: (await active(p)).isText };
  // past days are selectable (no min): December 2025 and a date years back
  await p.locator('#box .u431-open').first().click();
  await p.keyboard.press('PageUp'); await p.keyboard.press('PageUp');
  out.pastEnabled = await p.evaluate(() => !document.querySelector('.u431-d[data-iso="2026-10-10"]').disabled);
  await p.keyboard.press('Escape');
  // min / max
  await p.locator('#b_date').locator('xpath=preceding-sibling::span[1]//button').click();
  out.range = await p.evaluate(() => { const r = document.querySelector('.u431-pop'); const dis = iso => r.querySelector('[data-iso="' + iso + '"]').disabled; return { d4: dis('2026-12-04'), d5: dis('2026-12-05'), d20: dis('2026-12-20'), d21: dis('2026-12-21'), prev: r.querySelectorAll('.u431-nav')[0].disabled, next: r.querySelectorAll('.u431-nav')[1].disabled, title: r.querySelector('.u431-hd b').textContent }; });
  await p.keyboard.press('Escape');
  { const t = p.locator('#b_date').locator('xpath=preceding-sibling::span[1]//input');
    await t.fill('4.12.2026'); await t.press('Tab');
    out.rangeTyped = await p.evaluate(() => { const b = document.getElementById('b_date'); const t = b.previousElementSibling.querySelector('.u431-text'); return { value: b.value, invalid: t.getAttribute('aria-invalid'), hint: b.previousElementSibling.querySelector('.u431-hint').textContent }; });
    await t.fill('10.12.2026'); await t.press('Tab');
    out.rangeOk = await p.evaluate(() => document.getElementById('b_date').value); }
  // 5. keyboard
  await p.evaluate(() => { document.getElementById('a_date').value = '2026-12-03'; window.__events.length = 0; document.getElementById('a_date').focus(); });
  await p.keyboard.press('ArrowDown');
  const k = [];
  k.push(['open', await visible(p), (await active(p)).iso]);
  for (const key of ['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'End', 'Home', 'PageDown']) { await p.keyboard.press(key); k.push([key, (await active(p)).iso]); }
  k.push(['title', await p.evaluate(() => document.querySelector('.u431-hd b').textContent)]);
  await p.keyboard.press('Shift+PageDown'); k.push(['Shift+PageDown', (await active(p)).iso]);
  await p.keyboard.press('Shift+PageUp'); k.push(['Shift+PageUp', (await active(p)).iso]);
  out.keys = k;
  out.valueAfterArrows = await p.evaluate(() => document.getElementById('a_date').value);
  await p.keyboard.press('Enter');
  out.enter = await p.evaluate(() => ({ value: document.getElementById('a_date').value, events: window.__events.slice() }));
  await sleep(500);
  out.afterEnter = { visible: await visible(p), focus: (await active(p)).isText };
  await p.keyboard.press('ArrowDown'); await p.keyboard.press('Escape');
  out.esc = { visible: await visible(p), focus: (await active(p)).isText, modalClosed: await p.evaluate(() => window.__modalClosed) };
  // Tab away from the last day
  await p.keyboard.press('ArrowDown');
  await p.keyboard.press('Tab'); await p.keyboard.press('Tab'); await p.keyboard.press('Tab');
  out.tab = { visible: await visible(p), focus: await active(p) };
  // outside click
  await p.locator('#box .u431-open').first().click();
  await p.mouse.click(700, 600);
  out.outside = await visible(p);
  await p.close();

  // 6. inside a modal
  p = await fresh();
  await p.evaluate(() => { document.getElementById('m').classList.add('open'); document.getElementById('m_date').focus(); });
  await p.locator('#m .u431-open').click();
  out.modal = await p.evaluate(() => {
    const r = document.querySelector('.u431-pop'); const b = r.getBoundingClientRect();
    const top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
    return { stacked: r.contains(top), zPop: getComputedStyle(r).zIndex, zModal: getComputedStyle(document.getElementById('m')).zIndex };
  });
  await p.keyboard.press('Escape');
  out.modalEsc1 = { popup: await visible(p), modalClosed: await p.evaluate(() => window.__modalClosed), focus: (await active(p)).isText };
  await p.keyboard.press('Escape');
  out.modalEsc2 = await p.evaluate(() => window.__modalClosed);
  await p.close();

  // 9. placement
  for (const [w, h] of [[390, 844], [1440, 900]]) {
    p = await fresh({ viewport: { width: w, height: h } });
    const rects = {};
    await p.locator('#low_date').locator('xpath=preceding-sibling::span[1]//button').click();
    rects.low = await p.evaluate(() => { const r = document.querySelector('.u431-pop').getBoundingClientRect(); const f = document.getElementById('low_date').previousElementSibling.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, fieldTop: f.top, vw: innerWidth, vh: innerHeight }; });
    await p.keyboard.press('Escape');
    await p.locator('#box .u431-open').first().click();
    rects.top = await p.evaluate(() => { const r = document.querySelector('.u431-pop').getBoundingClientRect(); const f = document.querySelector('#box .u431-text').getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, fieldBottom: f.bottom, vw: innerWidth, vh: innerHeight }; });
    out['place' + w] = rects;
    await p.close();
  }

  // 13. reduced motion
  p = await fresh({ reducedMotion: 'reduce' });
  await p.evaluate(() => { document.getElementById('a_date').value = '2026-12-03'; });
  await p.locator('#box .u431-open').first().click();
  await p.locator('.u431-pop .u431-nav').nth(1).click();
  const rmState = await p.evaluate(() => ({ cls: document.querySelector('.u431-g').className, title: document.querySelector('.u431-hd b').textContent, sel: getComputedStyle(document.querySelector('.u431-sel')).transitionDuration, gridAnim: getComputedStyle(document.querySelector('.u431-g')).animationDuration }));
  await p.locator('.u431-pop [data-iso="2027-01-15"]').click();
  await sleep(150);
  out.reduced = { ...rmState, value: await p.evaluate(() => document.getElementById('a_date').value), closed: !(await visible(p)) };
  await p.close();

  // themes: tokens resolve in both (the circle and the card are not transparent)
  for (const theme of ['light', 'dark']) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    p = await ctx.newPage();
    await p.setContent(html.replace("data-theme='light'", `data-theme='${theme}'`));
    await p.evaluate(() => { document.getElementById('a_date').value = '2026-12-03'; });
    await p.locator('#box .u431-open').first().click();
    out['theme_' + theme] = await p.evaluate(() => { const c = getComputedStyle(document.querySelector('.u431-c')).backgroundColor, s = getComputedStyle(document.querySelector('.u431-sel')).backgroundColor, ink = getComputedStyle(document.querySelector('.u431-d')).color; return { card: c, sel: s, ink }; });
    await ctx.close();
  }
  await browser.close();
  console.log('RESULT' + JSON.stringify(out));
})().catch(e => { console.log('RESULT' + JSON.stringify({ fatal: String(e && e.stack || e) })); process.exit(0); });
"""


@pytest.fixture(scope="module")
def dom():
    if not (NODE and CHROMIUM and PLAYWRIGHT and Path(CHROMIUM).exists() and Path(PLAYWRIGHT).exists()):
        pytest.skip("U431_CHROMIUM / U431_PLAYWRIGHT not set")
    with tempfile.TemporaryDirectory() as tmp:
        harness = Path(tmp) / "harness.html"
        harness.write_text(harness_html(), encoding="utf-8")
        runner = Path(tmp) / "runner.js"
        runner.write_text(RUNNER, encoding="utf-8")
        env = {**os.environ, "PW": PLAYWRIGHT, "CHROMIUM": CHROMIUM, "HARNESS": str(harness), "HOME": tmp}
        result = subprocess.run([NODE, str(runner)], capture_output=True, text=True, timeout=180, env=env, cwd=tmp)
    line = next((l for l in result.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, result.stdout[-2000:] + result.stderr[-2000:]
    data = json.loads(line[6:])
    assert "fatal" not in data, data["fatal"]
    return data


@needs_browser
def test_no_script_errors(dom):
    assert dom["errors"] == []


@needs_browser
def test_real_element_is_still_a_date_input_and_wrapped(dom):
    assert dom["realType"] == "date" and dom["wrapped"] is True


@needs_browser
def test_programmatic_value_updates_the_visible_text_and_fires_nothing(dom):
    assert dom["initialText"] == ""
    assert dom["setValue"] == "2026-12-03" and dom["setText"] == "03.12.2026"
    assert dom["setEvents"] == []
    assert dom["clearedValue"] == "" and dom["clearedText"] == ""


@needs_browser
@pytest.mark.parametrize("typed", ["3.12.2026", "03.12.26", "3/12/2026", "3122026", "2026-12-03", "  3. 12. 2026 "])
def test_typed_entry_sets_iso_value_normalises_and_fires_events(dom, typed):
    r = dom["typed"][typed]
    assert r["value"] == "2026-12-03" and r["text"] == "03.12.2026" and r["invalid"] is None
    assert r["events"] == ["input:a_date", "change:a_date"] and r["onchange"] == 1, "the onchange attribute of the real element runs once"


@needs_browser
@pytest.mark.parametrize("typed", ["31.2.2026", "abc", "1.13.2026", "<b>x</b>"])
def test_invalid_entry_leaves_value_empty_and_marks_the_field(dom, typed):
    r = dom["invalid"][typed]
    assert r["value"] == "" and r["invalid"] == "true" and r["cls"] is True
    assert r["hint"] == "Zadaj dátum ako 3.12.2026" and r["hintHidden"] is False and "u431h_a_date" in r["describedBy"]
    assert "<" not in r["hintHtml"]


@needs_browser
def test_empty_field_is_a_valid_empty_value(dom):
    assert dom["emptyValid"] == {"value": "", "invalid": None, "hintHidden": True}


@needs_browser
def test_hostile_value_does_not_execute(dom):
    assert dom["hostile"] == {"value": "", "text": ""} and dom["pwn"] is True


@needs_browser
def test_disabled_label_focus_and_name(dom):
    assert dom["disabled"] == [True, True]
    assert dom["labelFocus"] is True and dom["focusForward"] is True
    assert dom["labelName"] == "Dátum"


@needs_browser
def test_field_marks_of_the_page_show_on_the_visible_field(dom):
    mid, after = dom["marks"]["mid"], dom["marks"]["after"]
    assert mid["cls"] is True and mid["aria"] == "true" and "fe_a_date" in mid["desc"]
    assert mid["noteAfter"] == "fe_a_date" and mid["noteVisible"] is True
    assert after == {"cls": False, "aria": None, "desc": None}


@needs_browser
def test_each_field_is_named_by_its_own_label_when_the_parent_holds_several(dom):
    assert dom["pairLabels"] == [["Prvý dátum", "p1_date", "p1_date"], ["Druhý dátum", "p2_date", "p2_date"]]


@needs_browser
def test_enhancer_covers_a_field_rendered_later(dom):
    assert dom["late"] == {"wrapped": True, "text": "02.03.2026", "value": "2026-03-02"}


@needs_browser
def test_open_pick_and_month_slide(dom):
    o = dom["open"]
    assert o["hidden"] is False and o["role"] == "dialog" and o["title"] == "december 2026" and o["first"] == "PoUtStŠtPiSoNe"
    assert o["days"] == 31 and o["selected"] == "3" and o["grid"] == "Dátumy" and o["prev"] == "Predchádzajúci mesiac" and o["expanded"] == "true"
    assert o["label3"] == "štvrtok, 3. december 2026"
    assert dom["openFocus"]["iso"] == "2026-12-03"
    assert "is-l" in dom["slide"]["cls"] and dom["slide"]["title"] == "január 2027" and dom["slide"]["anim"] == "u431-l"
    assert dom["pickedValue"] == "2026-12-10" and dom["pickedText"] == "10.12.2026"
    assert dom["pickedEvents"] == ["input:a_date", "change:a_date"] and dom["pickedOnchange"] >= 1
    assert dom["afterPick"] == {"visible": False, "focus": True}


@needs_browser
def test_past_days_are_selectable_without_min(dom):
    assert dom["pastEnabled"] is True


@needs_browser
def test_min_max_disable_days_and_stop_the_month_arrows(dom):
    assert dom["range"] == {"d4": True, "d5": False, "d20": False, "d21": True, "prev": True, "next": True, "title": "december 2026"}
    assert dom["rangeTyped"]["value"] == "" and dom["rangeTyped"]["invalid"] == "true" and dom["rangeTyped"]["hint"] == "Dátum je mimo povoleného rozsahu"
    assert dom["rangeOk"] == "2026-12-10"


@needs_browser
def test_keyboard_map(dom):
    keys = dom["keys"]
    assert keys[0] == ["open", True, "2026-12-03"]
    assert keys[1:8] == [["ArrowRight", "2026-12-04"], ["ArrowDown", "2026-12-11"], ["ArrowLeft", "2026-12-10"], ["ArrowUp", "2026-12-03"], ["End", "2026-12-06"], ["Home", "2026-11-30"], ["PageDown", "2026-12-30"]]
    assert keys[8] == ["title", "december 2026"]
    assert keys[9] == ["Shift+PageDown", "2027-12-30"] and keys[10] == ["Shift+PageUp", "2026-12-30"]
    assert dom["valueAfterArrows"] == "2026-12-03", "arrows only move the focus"
    assert dom["enter"]["value"] == "2026-12-30" and dom["enter"]["events"] == ["input:a_date", "change:a_date"]
    assert dom["afterEnter"] == {"visible": False, "focus": True}


@needs_browser
def test_esc_closes_and_returns_focus_to_the_field(dom):
    assert dom["esc"] == {"visible": False, "focus": True, "modalClosed": 0}


@needs_browser
def test_tab_away_and_outside_click_close_the_calendar(dom):
    assert dom["tab"]["visible"] is False and dom["tab"]["focus"]["inPop"] is False
    assert dom["outside"] is False


@needs_browser
def test_inside_a_modal_it_stacks_above_and_esc_closes_only_the_calendar(dom):
    assert dom["modal"]["stacked"] is True and int(dom["modal"]["zPop"]) > int(dom["modal"]["zModal"])
    assert dom["modalEsc1"] == {"popup": False, "modalClosed": 0, "focus": True}
    assert dom["modalEsc2"] == 1, "a second Esc reaches the dialog's own handler"


@needs_browser
@pytest.mark.parametrize("width", [390, 1440])
def test_popover_stays_inside_the_viewport_and_flips_above(dom, width):
    r = dom[f"place{width}"]
    for key in ("low", "top"):
        box = r[key]
        assert box["l"] >= 0 and box["r"] <= box["vw"] and box["t"] >= 0 and box["b"] <= box["vh"], box
    assert r["top"]["t"] >= r["top"]["fieldBottom"], "below the field when there is room"
    assert r["low"]["b"] <= r["low"]["fieldTop"], "above the field when there is no room below"


@needs_browser
def test_reduced_motion_final_states_without_slide_or_spring(dom):
    r = dom["reduced"]
    assert "is-l" not in r["cls"] and "is-r" not in r["cls"] and r["title"] == "január 2027"
    assert r["sel"].startswith("1e-06") or r["sel"] in ("0.001ms", "0s")
    assert r["value"] == "2027-01-15" and r["closed"] is True


@needs_browser
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_both_themes_resolve_the_tokens(dom, theme):
    t = dom["theme_" + theme]
    expected_card = {"light": "rgb(255, 255, 255)", "dark": "rgb(17, 34, 66)"}[theme]
    assert t["card"] == expected_card
    assert t["sel"] == "rgb(249, 168, 37)"
