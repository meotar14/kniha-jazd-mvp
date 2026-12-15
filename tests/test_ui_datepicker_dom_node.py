"""0.9.0 date picker: the value contract of the enhancer under node with a small fake DOM (no browser needed).
Covers: programmatic set updates the visible text, typed entry sets the ISO value and fires input+change, invalid entry leaves the value
empty and marks the field, an empty entry is valid, fields enhanced later, labels of a shared parent. The popover, stacking and keyboard
are checked in a real browser in test_ui_datepicker_dom.py (needs U431_CHROMIUM / U431_PLAYWRIGHT)."""
import json

import pytest

from ui_helpers import needs_node, run_node

NAMES = ["U431_TEXT", "u431", "u431Valid", "u431Iso", "u431Parts", "u431ParseTyped", "u431InRange", "formatDateSk", "u431Format", "u431El", "u431Arrow", "u431Enhance", "enhanceDateFields"]

FAKE_DOM = r"""
class FakeNode {
  constructor(tag) { this.tagName = String(tag).toUpperCase(); this.children = []; this.parentNode = null; this.attrs = {}; this.listeners = {}; this.dataset = {};
    this.id = ""; this.className = ""; this.tabIndex = 0; this.hidden = false; this.disabled = false; this.required = false; this.htmlFor = ""; this._text = ""; this.fired = []; }
  get parentElement() { return this.parentNode; }
  get previousElementSibling() { if (!this.parentNode) return null; const i = this.parentNode.children.indexOf(this); return i > 0 ? this.parentNode.children[i - 1] : null; }
  get classList() { const n = this; const list = () => n.className.split(/\s+/).filter(Boolean);
    return { add: (...c) => { n.className = [...new Set([...list(), ...c])].join(" "); }, remove: (...c) => { n.className = list().filter(x => !c.includes(x)).join(" "); },
      contains: c => list().includes(c), toggle(c, on) { (on === undefined ? !list().includes(c) : on) ? this.add(c) : this.remove(c); } }; }
  get textContent() { return this._text; } set textContent(v) { this._text = String(v); }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; } removeAttribute(k) { delete this.attrs[k]; }
  appendChild(n) { n.parentNode = this; this.children.push(n); return n; } append(...ns) { ns.forEach(n => this.appendChild(n)); }
  insertBefore(n, ref) { n.parentNode = this; this.children.splice(this.children.indexOf(ref), 0, n); return n; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  dispatchEvent(ev) { this.fired.push(ev.type); (this.listeners[ev.type] || []).forEach(f => f(ev)); return true; }
  focus() { document.activeElement = this; }
  matches(sel) { return sel === 'input[type="date"]' && this.tagName === "INPUT" && this.type === "date"; }
  all() { return this.children.flatMap(c => [c, ...c.all()]); }
  querySelectorAll(sel) { if (sel === "label[for]") return this.all().filter(n => n.tagName === "LABEL" && n.htmlFor); if (sel === 'input[type="date"]') return this.all().filter(n => n.matches(sel)); return []; }
  querySelector(sel) { return this.all().find(n => n.className.split(/\s+/).includes(sel.slice(1))) || null; }
}
class HTMLInputElement extends FakeNode {
  constructor() { super("input"); this._v = ""; this.type = "text"; }
  get value() { return this._v; }
  set value(v) { v = String(v); this._v = this.type === "date" ? (/^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "") : v; }
}
const root = new FakeNode("body");
const document = { activeElement: null, body: root, querySelectorAll: s => root.querySelectorAll(s),
  createElement(tag) { return tag === "input" ? new HTMLInputElement() : new FakeNode(tag); }, createElementNS(ns, tag) { return new FakeNode(tag); } };
function dateField(parent, id, value) { const el = new HTMLInputElement(); el.type = "date"; el.id = id; if (value) el.value = value; parent.appendChild(el); return el; }
function label(parent, text) { const l = new FakeNode("label"); l.textContent = text; parent.appendChild(l); return l; }
const textOf = el => el.previousElementSibling.children[0];
const typed = (el, s) => { const t = textOf(el); t.value = s; t.dispatchEvent({ type: "change", stopPropagation() {} }); };
"""


def scenario(body: str):
    return run_node(FAKE_DOM, NAMES, body)


@needs_node
def test_programmatic_value_updates_the_text_and_fires_nothing():
    out = scenario("""
      const div = new FakeNode("div"); root.appendChild(div); label(div, "Dátum"); const el = dateField(div, "t_date");
      enhanceDateFields(div);
      const t = textOf(el); const r = { wrapped: el.previousElementSibling.className, initial: t.value };
      el.value = "2026-12-03"; r.set = [el.value, t.value, el.fired.slice()];
      el.value = ""; r.cleared = [el.value, t.value];
      el.value = "<img src=x onerror=1>"; r.hostile = [el.value, t.value];
      console.log(JSON.stringify(r));""")
    assert out["wrapped"] == "u431-field" and out["initial"] == ""
    assert out["set"] == ["2026-12-03", "03.12.2026", []]
    assert out["cleared"] == ["", ""] and out["hostile"] == ["", ""]


@needs_node
@pytest.mark.parametrize("entry", ["3.12.2026", "03.12.26", "3/12/2026", "3122026", "2026-12-03"])
def test_typed_entry_sets_iso_normalises_and_fires_input_and_change(entry):
    out = scenario(f"""
      const div = new FakeNode("div"); root.appendChild(div); const el = dateField(div, "t_date"); enhanceDateFields(div);
      typed(el, {json.dumps(entry)});
      console.log(JSON.stringify([el.value, textOf(el).value, el.fired, textOf(el).getAttribute("aria-invalid")]));""")
    assert out == ["2026-12-03", "03.12.2026", ["input", "change"], None]


@needs_node
def test_second_identical_entry_fires_nothing_again():
    out = scenario("""
      const div = new FakeNode("div"); root.appendChild(div); const el = dateField(div, "t_date"); enhanceDateFields(div);
      typed(el, "3.12.2026"); typed(el, "03.12.2026");
      console.log(JSON.stringify(el.fired));""")
    assert out == ["input", "change"]


@needs_node
def test_invalid_entry_leaves_value_empty_and_marks_the_field_and_empty_is_valid():
    out = scenario("""
      const div = new FakeNode("div"); root.appendChild(div); const el = dateField(div, "t_date", "2026-12-03"); enhanceDateFields(div);
      const t = textOf(el), hint = el.previousElementSibling.children[2];
      typed(el, "31.2.2026");
      const bad = { value: el.value, aria: t.getAttribute("aria-invalid"), cls: t.className, hint: hint.textContent, hidden: hint.hidden, desc: t.getAttribute("aria-describedby"), text: t.value, fired: el.fired.slice() };
      typed(el, "");
      const empty = { value: el.value, aria: t.getAttribute("aria-invalid"), hidden: hint.hidden };
      console.log(JSON.stringify({ bad, empty }));""")
    assert out["bad"] == {"value": "", "aria": "true", "cls": "u431-text field-invalid", "hint": "Zadaj dátum ako 3.12.2026", "hidden": False,
                          "desc": "u431h_t_date", "text": "31.2.2026", "fired": ["input", "change"]}
    assert out["empty"] == {"value": "", "aria": None, "hidden": True}


@needs_node
def test_min_max_of_the_real_field_are_respected_for_typed_entries():
    out = scenario("""
      const div = new FakeNode("div"); root.appendChild(div); const el = dateField(div, "b_date"); el.setAttribute("min", "2026-12-05"); el.setAttribute("max", "2026-12-20"); enhanceDateFields(div);
      typed(el, "4.12.2026"); const low = [el.value, textOf(el).getAttribute("aria-invalid")];
      typed(el, "10.12.2026"); const ok = [el.value, textOf(el).getAttribute("aria-invalid")];
      typed(el, "21.12.2026"); const high = [el.value, textOf(el).getAttribute("aria-invalid")];
      console.log(JSON.stringify({ low, ok, high }));""")
    assert out == {"low": ["", "true"], "ok": ["2026-12-10", None], "high": ["", "true"]}


@needs_node
def test_field_rendered_later_gets_the_same_behaviour_once():
    out = scenario("""
      const first = new FakeNode("div"); root.appendChild(first); dateField(first, "a_date"); enhanceDateFields(document.body);
      const later = new FakeNode("div"); root.appendChild(later); label(later, "Dátum"); const el = dateField(later, "edit_trip_date", "2026-03-02");
      enhanceDateFields(later); enhanceDateFields(later); enhanceDateFields(document.body);
      const wrappers = later.children.filter(c => c.className === "u431-field").length;
      console.log(JSON.stringify([wrappers, textOf(el).value, el.dataset.u431, el.getAttribute("aria-hidden"), el.tabIndex]));""")
    assert out == [1, "02.03.2026", "1", "true", -1]


@needs_node
def test_each_field_gets_its_own_label_when_the_parent_holds_several():
    out = scenario("""
      const div = new FakeNode("div"); root.appendChild(div);
      label(div, "Vozidlo"); div.appendChild(new FakeNode("select")); const l1 = label(div, "Prvý dátum"); const a = dateField(div, "p1_date");
      const l2 = label(div, "Druhý dátum"); const b = dateField(div, "p2_date"); enhanceDateFields(div);
      const name = el => { const id = textOf(el).getAttribute("aria-labelledby"); return div.all().find(n => n.id === id).textContent; };
      console.log(JSON.stringify([name(a), name(b), l1.htmlFor, l2.htmlFor]));""")
    assert out == ["Prvý dátum", "Druhý dátum", "p1_date", "p2_date"]


@needs_node
def test_a_focus_on_the_real_field_and_el_focus_go_to_the_visible_text():
    out = scenario("""
      const div = new FakeNode("div"); root.appendChild(div); const el = dateField(div, "t_date"); enhanceDateFields(div);
      el.focus(); const viaFocus = document.activeElement === textOf(el);
      document.activeElement = null; el.dispatchEvent({ type: "focus" }); const viaEvent = document.activeElement === textOf(el);
      console.log(JSON.stringify([viaFocus, viaEvent]));""")
    assert out == [True, True]
