"""0.9.3 page: a plain receipt (no discount, VAT table, the reply even names the VAT as a discount) opens as a CALM row in the real page
(headless Chromium, own temporary profile): price 90 not amber, no note on the price, no sentence about a discount anywhere in the dialog.
The draft is made by the REAL backend (scenario `plain093` of test_ui_integrate090_server.py). Needs U431_CHROMIUM and U431_PLAYWRIGHT."""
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
needs_browser = pytest.mark.skipif(not (NODE and CHROMIUM and PLAYWRIGHT and Path(CHROMIUM).exists() and Path(PLAYWRIGHT).exists()), reason="U431_CHROMIUM / U431_PLAYWRIGHT not set (headless Chromium needed)")

RUNNER = r"""
const { chromium } = require(process.env.PW);
const fs = require('fs');
const URL_ = process.env.URL_;
const PNG = fs.readFileSync(process.env.RECEIPT);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ctl = async q => (await fetch(URL_ + '/__ctl?' + q)).json();
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM, headless: true });
  const out = {};
  const errors = [];
  await ctl('refuse=0&scan=on&scenario=plain093');
  const ctx = await browser.newContext({ viewport: { width: 1200, height: 900 } });
  const page = await ctx.newPage();
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(URL_ + '/ui');
  await page.waitForFunction(() => typeof guideCtx !== 'undefined' && guideCtx.planId !== null, null, { timeout: 15000 });
  await page.evaluate(() => openAddRefuel());
  await sleep(150);
  const before = (await ctl('x=1')).scan_calls;
  await page.setInputFiles('#scan_file', { name: 'r.png', mimeType: 'image/png', buffer: PNG });
  for (let i = 0; i < 60 && (await ctl('x=1')).scan_calls <= before; i++) await sleep(100);
  await page.waitForFunction(() => !!document.getElementById('r_price') && document.getElementById('r_price').value !== '' || !!document.getElementById('scan_summary'), null, { timeout: 15000 });
  await sleep(600);
  out.price = await page.evaluate(() => document.getElementById('r_price').value);
  out.priceNote = await page.evaluate(() => { const n = document.getElementById('fe_r_price'); return n ? { cls: n.className, text: n.innerText, title: n.getAttribute('title') } : null; });
  out.compare = await page.evaluate(() => !!document.querySelector('.scan-compare'));
  out.text = await page.evaluate(() => document.body.innerText);
  out.errors = errors;
  await browser.close();
  console.log('RESULT' + JSON.stringify(out));
})().catch(e => { console.log('RESULT' + JSON.stringify({ fatal: String(e && e.stack || e) })); process.exit(0); });
"""


@needs_browser
def test_a_plain_receipt_with_a_stale_discount_key_opens_calm_with_no_discount_sentence():
    with FakeServer() as server, tempfile.TemporaryDirectory() as tmp:
        receipt = Path(tmp) / "receipt.png"
        receipt.write_bytes(receipt_png(1))
        runner = Path(tmp) / "run.cjs"
        runner.write_text(RUNNER, encoding="utf-8")
        env = {**os.environ, "PW": PLAYWRIGHT, "CHROMIUM": CHROMIUM, "URL_": server.url, "RECEIPT": str(receipt), "HOME": tmp}
        result = subprocess.run([NODE, str(runner)], capture_output=True, text=True, timeout=300, env=env, cwd=tmp)
    line = next((l for l in result.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, result.stdout[-2000:] + result.stderr[-2000:]
    data = json.loads(line[6:])
    assert "fatal" not in data, data.get("fatal")
    assert data["errors"] == [] and data["price"].replace(",", ".").startswith("90")
    note = data["priceNote"]          # the calm note of a scanned field: "z bločku", never amber, no tooltip reason
    assert note and "scan-ok" in note["cls"] and note["text"] == "z bločku" and not note["title"]
    lowered = data["text"].lower()
    assert "zľav" not in lowered and "zaplatená suma" not in lowered and "skontroluj zaplatenú" not in lowered
