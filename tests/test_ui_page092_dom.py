"""0.9.2 page: the explanations of the receipt scan appear only on hover (title) or on a tap / click / Enter / Space (inline), the REAL page in headless
Chromium (own temporary profile, nothing visible) against the stdlib fake server of test_ui_integrate090_server.py (synthetic data only).
Needs U431_CHROMIUM and U431_PLAYWRIGHT, otherwise skipped. Set PAGE092_INDEX to another index.html (for example the one of v0.9.1) to see what is red there."""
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
if os.environ.get("PAGE092_INDEX"):
    fake.INDEX = Path(os.environ["PAGE092_INDEX"])

RUNNER = r"""
const { chromium } = require(process.env.PW);
const fs = require('fs');
const URL_ = process.env.URL_;
const COMBOS = JSON.parse(process.env.COMBOS);
const SHOTS = process.env.SHOTS || '';
const PNG = fs.readFileSync(process.env.RECEIPT);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ctl = async q => (await fetch(URL_ + '/__ctl?' + q)).json();

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM, headless: true });
  const results = {};
  for (const [width, theme, height, touch] of COMBOS) {
    const key = [theme, width, height, touch ? 'touch' : 'mouse'].join('-');
    const out = (results[key] = {});
    const errors = [];
    async function open(scanOn = true, opts = {}) {
      await ctl('refuse=0&scan=' + (scanOn ? 'on' : 'off') + '&scenario=marks');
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
    const T = id => ({
      text: document.getElementById('fe_' + id) ? document.getElementById('fe_' + id).innerText : null,
      noteTitle: document.getElementById('fe_' + id) ? document.getElementById('fe_' + id).getAttribute('title') : null,
      inputTitle: document.getElementById(id).getAttribute('title'),
      role: document.getElementById('fe_' + id) ? document.getElementById('fe_' + id).getAttribute('role') : null,
      tab: document.getElementById('fe_' + id) ? document.getElementById('fe_' + id).getAttribute('tabindex') : null,
      expanded: document.getElementById('fe_' + id) ? document.getElementById('fe_' + id).getAttribute('aria-expanded') : null,
      more: !!(document.getElementById('fe_' + id) && document.getElementById('fe_' + id).nextElementSibling && document.getElementById('fe_' + id).nextElementSibling.classList.contains('scan-more')),
      moreText: (document.getElementById('fe_' + id) && document.getElementById('fe_' + id).nextElementSibling && document.getElementById('fe_' + id).nextElementSibling.classList.contains('scan-more')) ? document.getElementById('fe_' + id).nextElementSibling.innerText : null,
    });
    const BAN = () => { const b = document.querySelector('.scan-compare'); return { text: b.innerText, title: b.getAttribute('title'), role: b.getAttribute('role'), tab: b.getAttribute('tabindex'), expanded: b.getAttribute('aria-expanded') }; };
    const NOTES = () => [...document.querySelectorAll('#scan_notes li')].filter(li => li.getBoundingClientRect().height > 0 && li.innerText.trim()).map(li => li.innerText.trim());
    const CARD = () => document.querySelector('.modal-card.scan-active') ? document.querySelector('.modal-card.scan-active').innerText : document.body.innerText;
    try {
      let p = await open(true);
      await openDialog(p);
      await scanOf(p, 'marks');
      await rowButton(p, 0);
      out.a = { liters: await p.evaluate(T, 'r_liters'), date: await p.evaluate(T, 'r_date'), city: await p.evaluate(T, 'r_city'), ban: await p.evaluate(BAN), notes: await p.evaluate(NOTES), card: await p.evaluate(CARD) };
      await shot(p, 'amber');
      // click on the field note, again, then keyboard on it
      out.click = [];
      await p.click('#fe_r_liters'); out.click.push(await p.evaluate(T, 'r_liters'));
      await p.click('#fe_r_liters'); out.click.push(await p.evaluate(T, 'r_liters'));
      await p.focus('#fe_r_liters'); await p.keyboard.press('Enter'); out.click.push(await p.evaluate(T, 'r_liters'));
      await p.keyboard.press('Space'); out.click.push(await p.evaluate(T, 'r_liters'));
      await p.keyboard.press('Space'); out.click.push(await p.evaluate(T, 'r_liters'));
      await p.keyboard.press('Enter'); out.click.push(await p.evaluate(T, 'r_liters'));
      out.tapNote = await p.evaluate(() => document.activeElement.id);
      // the banner: click, click, keyboard
      out.ban = [];
      await p.evaluate(() => { document.querySelector('.modal-card.scan-active').scrollTop = 0; document.querySelector('.scan-compare').click(); });   // a script click: no automatic scroll helps, only the page itself may bring the list into view
      out.ban.push({ b: await p.evaluate(BAN), notes: await p.evaluate(NOTES) });
      await shot(p, 'banner-open');
      await sleep(150);
      out.geo = await p.evaluate(() => {
        const R = e => { const r = e.getBoundingClientRect(); return { t: r.top, b: r.bottom, l: r.left, r: r.right }; };
        const card = document.querySelector('.modal-card.scan-active'), save = document.getElementById('r_save'), ul = document.getElementById('scan_notes');
        const lis = [...ul.querySelectorAll('li')].filter(li => li.getBoundingClientRect().height > 0);
        const first = lis[0].getBoundingClientRect();
        const hit = document.elementFromPoint(first.left + Math.min(40, first.width / 2), first.top + first.height / 2);
        return { card: R(card), save: R(save), banner: R(document.querySelector('.scan-compare')), ul: R(ul), lis: lis.map(R), hitSave: !!(hit && (hit === save || save.contains(hit))), hitText: hit ? (hit.innerText || hit.tagName).slice(0, 40) : null,
          inDom: ul.previousElementSibling === document.querySelector('.scan-compare'), vh: window.innerHeight };
      });
      await p.click('.scan-compare'); out.ban.push({ b: await p.evaluate(BAN), notes: await p.evaluate(NOTES) });
      await p.focus('.scan-compare'); await p.keyboard.press('Enter'); out.ban.push({ b: await p.evaluate(BAN), notes: await p.evaluate(NOTES) });
      await p.keyboard.press('Space'); out.ban.push({ b: await p.evaluate(BAN), notes: await p.evaluate(NOTES) });
      await p.keyboard.press('Space'); out.ban.push({ b: await p.evaluate(BAN), notes: await p.evaluate(NOTES) });
      out.saved = (await ctl('x=1')).saved;
      // opened state resets with another row
      out.openRow = await p.evaluate(() => document.querySelector('.scan-compare').getAttribute('aria-expanded'));
      await backToList(p); await rowButton(p, 1);
      out.row2 = { ban: await p.evaluate(BAN), notes: await p.evaluate(NOTES), card: await p.evaluate(CARD) };
      await backToList(p); await rowButton(p, 0);
      out.reopen = { ban: await p.evaluate(BAN), notes: await p.evaluate(NOTES) };
      // plan warning follows the date
      await p.evaluate(() => { r_date.value = '2027-03-05'; r_date.dispatchEvent(new Event('input', { bubbles: true })); r_date.dispatchEvent(new Event('change', { bubbles: true })); });
      await sleep(150);
      out.plan = { notes: await p.evaluate(NOTES), card: await p.evaluate(CARD) };
      await shot(p, 'plan');
      // a refusal of the server stays a visible red line
      await p.evaluate(() => { r_date.value = '2026-12-03'; r_date.dispatchEvent(new Event('input', { bubbles: true })); });
      await refuseSave(p, 404);
      out.refuse = await p.evaluate(() => { const m = document.getElementById('modal_refuel_msg'); return { text: m.innerText, error: m.classList.contains('error'), h: m.getBoundingClientRect().height }; });
      await ctl('refuse=0');
      await p.evaluate(() => { const m = document.getElementById('modal_refuel_msg'); m.textContent = ''; });
      // the duplicate row: the sentence is visible without any toggle
      await backToList(p); await rowButton(p, 2);
      out.dup = { ban: await p.evaluate(BAN), notes: await p.evaluate(NOTES), card: await p.evaluate(CARD) };
      await p._ctx.close();
    } catch (e) { out.err = String(e).slice(0, 400); }
    try {
      // a warning with no amber field behind it stays a visible bullet, the line is amber and is no toggle
      let p = await open(true);
      await openDialog(p);
      await scanOf(p, 'cut');
      out.cut = await p.evaluate(() => { const b = document.querySelector('.scan-compare'); return { cls: b.className, role: b.getAttribute('role'), title: b.getAttribute('title'), ctl: b.getAttribute('aria-controls'), notes: [...document.querySelectorAll('#scan_notes li')].filter(li => li.getBoundingClientRect().height > 0 && li.innerText.trim()).map(li => li.innerText.trim()), card: document.querySelector('.modal-card.scan-active').innerText, noteText: (document.getElementById('fe_r_liters') || {}).innerText }; });
      await shot(p, 'warning-only');
      await p._ctx.close();
    } catch (e) { out.err_cut = String(e).slice(0, 400); }
    try {
      // an input with its OWN title gets it back; editing the field while the more-line is open removes note and line
      let p = await open(true);
      await openDialog(p);
      await scanOf(p, 'marks');
      await p.evaluate(() => { document.getElementById('r_liters').setAttribute('title', 'Vlastný popis'); document.getElementById('r_liters').setAttribute('aria-description', 'vlastný opis'); document.getElementById('r_city').setAttribute('aria-description', 'opis mesta'); });
      await rowButton(p, 0);
      out.own = { during: await p.evaluate(() => document.getElementById('r_liters').getAttribute('title')), ctl: await p.evaluate(() => document.querySelector('.scan-compare').getAttribute('aria-controls')), list: await p.evaluate(() => !!document.getElementById('scan_notes')) };
      await p.click('#fe_r_liters');
      out.own.openMore = await p.evaluate(() => !!document.querySelector('#fe_r_liters + .scan-more'));
      await p.evaluate(() => { const i = document.getElementById('r_liters'); i.value = '40'; i.dispatchEvent(new Event('input', { bubbles: true })); });
      out.own.afterEdit = await p.evaluate(() => ({ note: !!document.getElementById('fe_r_liters'), more: document.querySelectorAll('.scan-more').length, title: document.getElementById('r_liters').getAttribute('title'), desc: document.getElementById('r_liters').getAttribute('aria-description'), cls: document.getElementById('r_liters').className }));
      await backToList(p);
      out.own.afterList = await p.evaluate(() => ({ title: document.getElementById('r_liters').getAttribute('title'), desc: document.getElementById('r_liters').getAttribute('aria-description'), more: document.querySelectorAll('.scan-more').length, dateTitle: document.getElementById('r_date').getAttribute('title'), cityDesc: document.getElementById('r_city').getAttribute('aria-description') }));
      await p._ctx.close();
    } catch (e) { out.err_own = String(e).slice(0, 400); }
    try {
      let p = await open(true);
      await openDialog(p);
      await scanOf(p, 'slip');
      out.slip = await p.evaluate(() => { const b = document.querySelector('.scan-compare'); return { cls: b.className, role: b.getAttribute('role'), title: b.getAttribute('title'), notes: [...document.querySelectorAll('#scan_notes li')].filter(li => li.getBoundingClientRect().height > 0 && li.innerText.trim()).map(li => li.innerText.trim()) }; });
      await p._ctx.close();
    } catch (e) { out.err_slip = String(e).slice(0, 400); }
    try {
      // the tooltip of an amber date is on the VISIBLE text field too, and goes with the mark
      let p = await open(true);
      await openDialog(p);
      await scanOf(p, 'marks');
      await p.evaluate(() => { document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').setAttribute('title', 'Vlastný'); });
      await rowButton(p, 0);
      const vt = () => p.evaluate(() => document.getElementById('r_date').previousElementSibling.querySelector('.u431-text').getAttribute('title'));
      out.dt = { during: await vt() };
      await backToList(p);
      out.dt.after = await vt();
      await p._ctx.close();
    } catch (e) { out.err_dt = String(e).slice(0, 400); }
    try {
      const p = await open(false);
      await openDialog(p);
      out.off = await p.evaluate(() => ({ notes: !!document.getElementById('scan_notes'), compare: !!document.querySelector('.scan-compare'), titles: ['r_date', 'r_liters', 'r_price', 'r_city'].map(i => document.getElementById(i).getAttribute('title')), marks: document.querySelectorAll('.scan-mark').length }));
      await p._ctx.close();
    } catch (e) { out.err_off = String(e).slice(0, 400); }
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
COMBOS = [(1440, "light", 900, False), (390, "dark", 844, True), (320, "dark", 640, True)]


@pytest.fixture(scope="module")
def runs():
    return run_combos([list(c) for c in COMBOS], os.environ.get("PAGE092_SHOTS", ""))


@pytest.fixture(params=["-".join([t, str(w), str(h), "touch" if tc else "mouse"]) for (w, t, h, tc) in COMBOS])
def r(request, runs):
    return runs[request.param]


def is_touch(r):
    return r["refuel_card"]["coarse"]




SERVER_SENTENCES = ["Dátum je nejednoznačný.", "Litre × cena sa nerovnajú sume.", "Vytlačená krajina nie je SK.", "Litre × cena za liter sa nerovnajú sume, skontroluj bloček."]
SHORT = "z bločku – skontroluj"


@needs_browser
def test_no_script_errors_and_the_run_finished(r):
    assert not [k for k in r if k.startswith("err") and k != "errors"], {k: v for k, v in r.items() if k.startswith("err")}
    assert r["errors"] == []


@needs_browser
def test_an_amber_note_shows_only_the_short_text_and_its_title_holds_the_reason(r):
    for key, reason in (("liters", "Litre × cena sa nerovnajú sume."), ("date", "Dátum je nejednoznačný.")):
        n = r["a"][key]
        assert n["text"] == SHORT
        assert n["noteTitle"] == reason and n["inputTitle"] == reason   # hovering the note or the amber input shows it
    assert r["a"]["city"]["text"] == "z bločku" and r["a"]["city"]["noteTitle"] is None and r["a"]["city"]["role"] is None   # the calm note stays as it was


@needs_browser
def test_no_server_sentence_is_visible_in_the_card_or_the_bullets_list(r):
    assert r["a"]["notes"] == []
    for sentence in SERVER_SENTENCES:
        assert sentence not in r["a"]["card"]
        assert sentence in r["a"]["ban"]["title"]   # one per line in the title of the amber line
    assert r["a"]["ban"]["text"] == "Porovnaj hodnoty s bločkom." and r["a"]["ban"]["title"].split("\n") == SERVER_SENTENCES


@needs_browser
def test_the_note_under_a_field_toggles_with_click_and_with_keyboard(r):
    states = [(c["expanded"], c["more"]) for c in r["click"]]
    assert states == [("true", True), ("false", False), ("true", True), ("false", False), ("true", True), ("false", False)]   # click, click, Enter, Space, Space, Enter
    assert r["click"][0]["moreText"] == "Litre × cena sa nerovnajú sume." and r["click"][0]["text"] == SHORT and r["click"][0]["role"] == "button" and r["click"][0]["tab"] == "0"
    assert r["tapNote"] == "fe_r_liters"   # the toggle keeps the focus


@needs_browser
def test_the_amber_line_toggles_the_sentences_inline_with_click_and_with_keyboard(r):
    assert [b["b"]["expanded"] for b in r["ban"]] == ["true", "false", "true", "false", "true"]
    assert [b["notes"] for b in r["ban"]] == [SERVER_SENTENCES, [], SERVER_SENTENCES, [], SERVER_SENTENCES]
    assert r["a"]["ban"]["role"] == "button" and r["a"]["ban"]["tab"] == "0" and r["a"]["ban"]["expanded"] == "false"
    assert r["saved"] == 0   # Enter and Space on the controls never save


@needs_browser
def test_the_opened_state_belongs_to_the_opened_row_and_resets_with_another_row(r):
    assert r["openRow"] == "true"
    assert r["row2"]["ban"]["expanded"] == "false" and r["row2"]["notes"] == [] and r["row2"]["ban"]["title"] == "Dátum na bločku sa nepodarilo prečítať."
    assert r["reopen"]["ban"]["expanded"] == "false" and r["reopen"]["notes"] == []


@needs_browser
def test_the_plan_warning_the_duplicate_sentence_and_the_red_line_stay_visible(r):   # green on v0.9.1 as well: they must not go away
    assert "Pre tento mesiac nemáš plán, tankovanie sa možno neuloží." in r["plan"]["notes"] and "Pre tento mesiac nemáš plán" in r["plan"]["card"]
    assert "Tankovanie s týmto dátumom a litrami už existuje." in r["dup"]["notes"] and "už existuje" in r["dup"]["card"]
    assert r["refuse"]["text"] == "Mesačný plán sa nenašiel." and r["refuse"]["error"] is True and r["refuse"]["h"] > 0


@needs_browser
def test_with_the_scan_off_nothing_of_it_is_in_the_page(r):
    assert r["off"] == {"notes": False, "compare": False, "titles": [None, None, None, None], "marks": 0}


@needs_browser
def test_a_warning_with_no_amber_field_is_amber_visible_and_no_toggle(r):
    c = r["cut"]
    assert "scan-calm" not in c["cls"] and c["role"] is None and c["title"] is None and c["ctl"] is None
    assert c["notes"] == ["Text strany bol príliš dlhý, časť sa nečítala."] and "časť sa nečítala" in c["card"]
    assert c["noteText"] == "z bločku"   # the fields themselves are calm


@needs_browser
def test_a_row_with_an_amber_field_keeps_the_sentences_behind_the_tooltip_and_the_line_controls_the_list(r):
    assert r["a"]["ban"]["role"] == "button" and r["own"]["ctl"] == "scan_notes" and r["own"]["list"] is True
    assert r["a"]["notes"] == []


@needs_browser
def test_a_title_the_input_had_before_the_mark_comes_back_and_editing_removes_note_and_more_line(r):
    o = r["own"]
    assert o["during"] == "Litre × cena sa nerovnajú sume." and o["openMore"] is True
    assert o["afterEdit"]["note"] is False and o["afterEdit"]["more"] == 0
    assert o["afterEdit"]["title"] == "Vlastný popis" and o["afterEdit"]["cls"].find("scan-check") < 0
    assert o["afterList"]["title"] == "Vlastný popis" and o["afterList"]["more"] == 0 and o["afterList"]["dateTitle"] is None
    assert o["afterList"]["cityDesc"] == "opis mesta"   # a calm mark never set aria-description, so it never removes it


@needs_browser
def test_the_compare_line_has_no_button_role_without_server_texts(r):
    assert r["dup"]["ban"]["role"] is None and r["dup"]["ban"]["tab"] is None and r["dup"]["ban"]["title"] is None


@needs_browser
def test_the_opened_sentences_sit_directly_under_the_line_and_are_fully_visible_above_the_save_button(r):
    g = r["geo"]
    assert g["inDom"] is True   # the list follows the line in the DOM
    assert 0 <= g["ul"]["t"] - g["banner"]["b"] <= 14, g   # adjacent, not 300 px lower
    assert len(g["lis"]) == 4
    for li in g["lis"]:
        assert li["t"] >= g["card"]["t"] - 1 and li["b"] <= g["card"]["b"] + 1 and li["b"] <= g["vh"], g   # inside the visible card area
        assert li["b"] <= g["save"]["t"] + 1 or not (g["save"]["b"] > g["save"]["t"]), g   # above the sticky save button
    assert g["hitSave"] is False, g


@needs_browser
def test_a_possible_terminal_slip_duplicate_warning_stays_visible_by_its_code(r):
    s = r["slip"]
    assert "scan-calm" not in s["cls"] and s["role"] == "button"   # the amber total still carries the line as a toggle
    assert s["notes"] == ["Možný duplikát potvrdenky z terminálu (rovnaká suma, bez litrov), skontroluj ho."]
    assert "Možný duplikát" not in s["title"].replace("Možný duplikát potvrdenky z terminálu.", "") and "Litre × cena za liter" in s["title"]   # the other sentence waits behind the tooltip


@needs_browser
def test_the_tooltip_of_an_amber_date_is_on_the_visible_text_field_and_goes_with_the_mark(r):
    assert r["dt"]["during"] == "Dátum je nejednoznačný." and r["dt"]["after"] == "Vlastný"
