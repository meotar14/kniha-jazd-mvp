"""A very small fake DOM for the scan page tests (node, no browser, no dependency).

It is only as big as the scan code needs: elements with children, attributes, classes, listeners, a registry-free getElementById
(walks the tree below document.body), moving nodes between parents. Setting innerHTML or insertAdjacentHTML THROWS, so a test
proves the scan code never builds markup from text.
"""
FAKE_DOM_JS = r"""
class FNode {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase(); this.children = []; this.parentNode = null; this.attrs = {}; this._text = "";
    this.listeners = {}; this._classes = new Set(); this.value = ""; this.disabled = false; this.checked = false; this.hidden = false;
    this.style = {}; this.onclick = null; this.files = []; this.tabIndex = 0; this.offsetParent = {};
    const self = this;
    this.classList = {
      add: (...c) => c.forEach(x => self._classes.add(x)), remove: (...c) => c.forEach(x => self._classes.delete(x)),
      contains: c => self._classes.has(c), toggle: (c, f) => { const on = f === undefined ? !self._classes.has(c) : Boolean(f); if (on) self._classes.add(c); else self._classes.delete(c); return on; },
    };
  }
  get id() { return this.attrs.id || ""; } set id(v) { this.attrs.id = String(v); }
  get className() { return Array.from(this._classes).join(" "); } set className(v) { this._classes = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get type() { return this.attrs.type || ""; } set type(v) { this.attrs.type = String(v); }
  get accept() { return this.attrs.accept || ""; } set accept(v) { this.attrs.accept = String(v); }
  get href() { return this.attrs.href || ""; } set href(v) { this.attrs.href = String(v); }
  get src() { return this.attrs.src || ""; } set src(v) { this.attrs.src = String(v); }
  get parentElement() { return this.parentNode; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === document.body; }
  get nextSibling() { const p = this.parentNode; if (!p) return null; return p.children[p.children.indexOf(this) + 1] || null; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(""); }
  set textContent(v) { this.children.forEach(c => { c.parentNode = null; }); this.children = []; this._text = String(v); }
  set innerHTML(v) { throw new Error("innerHTML used"); }
  get innerHTML() { return ""; }
  insertAdjacentHTML() { throw new Error("insertAdjacentHTML used"); }
  appendChild(c) { if (typeof c === "string") c = document.createTextNode(c); if (c.parentNode) c.remove(); c.parentNode = this; this.children.push(c); return c; }
  append(...cs) { cs.forEach(c => this.appendChild(c)); }
  replaceChildren(...cs) { this.textContent = ""; cs.forEach(c => this.appendChild(c)); }
  remove() { const p = this.parentNode; if (p) { p.children.splice(p.children.indexOf(this), 1); this.parentNode = null; } }
  insertAdjacentElement(pos, el) {
    if (el.parentNode) el.remove();
    if (pos === "afterend") { const p = this.parentNode; el.parentNode = p; p.children.splice(p.children.indexOf(this) + 1, 0, el); }
    else if (pos === "beforebegin") { const p = this.parentNode; el.parentNode = p; p.children.splice(p.children.indexOf(this), 0, el); }
    else if (pos === "beforeend") this.appendChild(el);
    else { el.parentNode = this; this.children.unshift(el); }
    return el;
  }
  after(el) { return this.insertAdjacentElement("afterend", el); }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; } hasAttribute(k) { return k in this.attrs; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  dispatch(t, ev = {}) { ev = { type: t, target: this, preventDefault() {}, stopPropagation() {}, ...ev }; (this.listeners[t] || []).forEach(f => f(ev)); const h = this["on" + t]; if (typeof h === "function") h(ev); return ev; }
  click() { if (this.disabled) return; this.dispatch("click"); }
  focus() { if (!this.disabled) document.activeElement = this; }
  contains(n) { while (n) { if (n === this) return true; n = n.parentNode; } return false; }
  walk(fn) { fn(this); this.children.forEach(c => c.walk(fn)); }
  all() { const out = []; this.walk(n => out.push(n)); return out; }
  find(pred) { return this.all().filter(pred); }
  byClass(c) { return this.find(n => n._classes.has(c)); }
  byTag(t) { return this.find(n => n.tagName === t.toUpperCase()); }
}
const document = {
  body: new FNode("body"), activeElement: null,
  createElement: t => new FNode(t), createTextNode: s => { const n = new FNode("#text"); n._text = String(s); return n; },
  getElementById: id => document.body.all().find(n => n.id === id) || null,
  addEventListener() {}, querySelectorAll: () => [],
};
function mk(tag, id, parent, extra = {}) { const e = new FNode(tag); if (id) e.id = id; Object.assign(e, extra); (parent || document.body).appendChild(e); if (id) globalThis[id] = e; return e; }
// the static refuel dialog of the page (ids as in index.html)
function buildRefuelDialog() {
  const modal = mk("div", "modal_refuel"); modal.className = "modal";
  const card = mk("div", "", modal); card.className = "modal-card";
  const head = mk("div", "", card); head.className = "modal-head";
  mk("h2", "modal_refuel_title", head).textContent = "Tankovanie";
  mk("button", "refuel_close", head).textContent = "Zavrieť";
  const msg = mk("p", "modal_refuel_msg", card); msg.className = "modal-msg";
  mk("label", "", card).textContent = "Vozidlo"; mk("select", "r_vehicle", card, { value: "1" });
  mk("label", "", card).textContent = "Dátum"; mk("input", "r_date", card, { type: "date", value: "2026-12-01" });
  mk("label", "", card).textContent = "Litre"; mk("input", "r_liters", card, { type: "number", value: "" });
  mk("label", "", card).textContent = "Cena tankovania (€)"; mk("input", "r_price", card, { type: "number", value: "" });
  mk("label", "", card).textContent = "Mesto tankovania (voliteľné)"; mk("input", "r_city", card, { value: "" });
  const lab = mk("label", "", card); mk("input", "r_foreign", lab, { type: "checkbox" }); lab.appendChild(document.createTextNode(" Tankovanie v zahraničí"));
  mk("label", "", card).textContent = "Tachometer (voliteľne)"; mk("input", "r_odo", card, { type: "number", value: "" });
  mk("button", "r_save", card).textContent = "Uložiť tankovanie";
  return modal;
}
const urls = { made: [], revoked: [] };
globalThis.URL = { createObjectURL: f => { const u = "blob:fake/" + (urls.made.length + 1); urls.made.push(u); return u; }, revokeObjectURL: u => urls.revoked.push(u) };
"""
