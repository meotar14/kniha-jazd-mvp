"""0.7.0 page stream: CSV header rule like Python csv, ... (node-based, no browser, invented data)."""
import csv
import html as htmllib
import io
import json
import re

import pytest

from ui_helpers import inline_script as inline_script_text, needs_node, run_node


def _options(text):
    out = run_node("", ["escapeAttr", "esc", "csvHeaderOptions"], f"console.log(JSON.stringify({{ html: csvHeaderOptions({json.dumps(text)}) }}));")
    return out["html"]


def _values(text):
    return [htmllib.unescape(v) for v in re.findall(r'<option value="([^"]*)">', _options(text))]


# ---- G5: a quote counts only at the very start of a field (csv default dialect) ----

@needs_node
def test_g5_quote_after_leading_spaces_is_a_literal_character_like_in_python_csv():
    header = '  "a",b'
    assert list(csv.reader(io.StringIO(header)))[0] == ['  "a"', "b"]   # what the server sees
    assert _values(header) == ['  "a"', "b"]


@needs_node
def test_g5_quote_in_the_middle_of_a_field_is_literal_and_does_not_hide_the_delimiter():
    header = 'ab"c,d"e,f'
    assert list(csv.reader(io.StringIO(header)))[0] == ['ab"c', 'd"e', "f"]
    assert _values(header) == ['ab"c', 'd"e', "f"]


@needs_node
def test_g5_text_after_a_closing_quote_stays_in_the_field_like_in_python_csv():
    header = '"Name, x" ,b'
    assert list(csv.reader(io.StringIO(header)))[0] == ["Name, x ", "b"]
    assert _values(header) == ["Name, x ", "b"]


@needs_node
@pytest.mark.parametrize("header", [
    'name,addr',
    '"name","addr"',
    '"Name, full",addr,km',
    '"say ""hi""",b',
    'a;b;c',
    '"a;b";c;d',
    ' "x",y',
    'a"b;c',
    '"a"b,c',
])
def test_g5_page_header_cells_equal_python_csv_for_the_same_delimiter(header):
    # delimiter as the page votes it (quotes ignored); Python gets the same one
    plain = re.sub(r'"[^"]*"', "", header)
    delimiter = ";" if plain.count(";") > plain.count(",") else ","
    expected = list(csv.reader(io.StringIO(header), delimiter=delimiter))[0]
    assert _values(header) == expected


# ---- G5 (2): the delimiter vote ignores delimiters inside quoted text ----

@needs_node
def test_g5_vote_ignores_a_comma_inside_quotes():
    assert _values('"Názov, s.r.o.";Adresa') == ["Názov, s.r.o.", "Adresa"]


# ---- G3: no English browser text on file inputs ----

from ui_helpers import INDEX_HTML  # noqa: E402

HTML = INDEX_HTML.read_text(encoding="utf-8")
FILE_INPUT_IDS = ["s_logo_file", "import_customers_file", "backup_import_file"]


def test_g3_page_language_is_slovak():
    assert re.search(r'<html lang="sk">', HTML)


def test_g3_every_file_input_of_the_page_is_known_here():
    # a new file input must be added to the list above (and get the Slovak picker block), not slip in with the browser's English text
    found = re.findall(r"<input\b[^>]*type=[\"']file[\"'][^>]*>", HTML)
    ids = [re.search(r'id="([^"]+)"', tag).group(1) for tag in found]
    assert sorted(ids) == sorted(FILE_INPUT_IDS)
    assert not re.search(r"type=\\?[\"']file", HTML.split("<script>", 1)[1]), "a file input made by the script"


@pytest.mark.parametrize("fid", FILE_INPUT_IDS)
def test_g3_file_input_has_a_slovak_label_button_and_a_name_text_and_keeps_its_id(fid):
    block = re.search(rf'<div class="file-pick">\s*(<input id="{fid}"[^>]*/>)\s*<label class="file-btn" for="{fid}">([^<]*)</label>\s*<span class="file-name" id="{fid}_name">([^<]*)</span>\s*</div>', HTML)
    assert block, fid
    assert 'type="file"' in block.group(1) and 'class="file-native"' in block.group(1) and f'aria-describedby="{fid}_name"' in block.group(1)
    assert block.group(2) == "Vybrať súbor"
    assert block.group(3) == "Nevybraný súbor"


def test_g3_the_native_input_stays_focusable_and_the_focus_ring_is_drawn_on_the_label():
    css = HTML.split("<style>", 1)[1].split("</style>", 1)[0]
    native = re.search(r"\.file-pick input\.file-native\s*\{([^}]*)\}", css).group(1)
    assert "display: none" not in native and "visibility: hidden" not in native   # would drop it from the tab order
    assert re.search(r"\.file-native:focus-visible ~ \.file-btn\s*\{[^}]*outline", css)
    assert "::file-selector-button" not in css


FILE_STUBS = """
const nodes = {};
const document = { getElementById: id => nodes[id] || null };
"""


@needs_node
@pytest.mark.parametrize("files,expected", [([], "Nevybraný súbor"), (["zakaznici 2026.csv"], "zakaznici 2026.csv"), (None, "Nevybraný súbor")])
def test_g3_picked_file_name_is_shown_and_reset(files, expected):
    out = run_node(FILE_STUBS, ["showPickedFileName"], f"""
      nodes.x_name = {{ textContent: "?" }};
      const files = {json.dumps(files)};
      showPickedFileName({{ id: "x", files: files === null ? null : files.map(name => ({{ name }})) }});
      console.log(JSON.stringify({{ text: nodes.x_name.textContent }}));
    """)
    assert out["text"] == expected


def test_g3_any_file_input_change_updates_the_name_through_one_listener():
    assert re.search(r'document\.addEventListener\("change", event => \{ if \(event\.target && event\.target\.type === "file"\) showPickedFileName\(event\.target\); \}\);', HTML)


# ---- G4: contrast of the field border (WCAG 2.x formula on the token values of the page) ----

CSS = HTML.split("<style>", 1)[1].split("</style>", 1)[0]


def _lum(hex_color):
    rgb = [int(hex_color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a, b):
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _tokens(block_start):
    block = CSS.split(block_start, 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", block))


LIGHT = _tokens(":root {")
DARK = {**LIGHT, **_tokens('body[data-theme="dark"] {')}


@pytest.mark.parametrize("theme,tokens", [("light", LIGHT), ("dark", DARK)])
def test_g4_field_border_has_3_to_1_against_every_surface_a_field_sits_on(theme, tokens):
    assert "field-line" in tokens, "token --field-line is missing"
    for surface in ("card", "panel", "bg"):
        assert _ratio(tokens["field-line"], tokens[surface]) >= 3.0, (theme, surface, _ratio(tokens["field-line"], tokens[surface]))


def test_g4_text_inputs_selects_textareas_and_the_header_controls_use_the_field_border_but_buttons_do_not():
    rule = re.search(r"input:where\(:not\(\[type=\"checkbox\"\], \[type=\"radio\"\], \[type=\"file\"\]\)\), select, textarea\s*\{([^}]*)\}", CSS)
    assert rule and "border-color: var(--field-line)" in rule.group(1)
    assert re.search(r"\.ctl \{[^}]*border: 1px solid var\(--field-line\)", CSS)
    # the error mark of a field must still win over the new border colour
    assert re.search(r"input\.field-invalid, select\.field-invalid \{ border-color: var\(--danger\)", CSS)
    assert re.search(r"^\s*button \{[^}]*border: 1px solid var\(--btn-line\)", CSS, re.M)


def test_g4_form_fields_keep_16px_so_ios_does_not_zoom_on_focus():
    # already there before 0.7.0 (base rule 16px, and a block for narrow or coarse screens): pinned so it stays
    assert re.search(r"input, select, button \{[^}]*font-size: 16px", CSS, re.S)
    assert re.search(r"@media \(max-width: 700px\), \(pointer: coarse\) \{\s*input, select, textarea \{ font-size: 16px; \}", CSS)


# ---- G2: layout polish (CSS and markup only; controls, ids and handlers untouched) ----

def test_g2_backup_card_is_full_width_with_headings_and_spaced_checklists():
    assert '<div class="card card-wide admin-only">\n            <h2>Záloha a obnova</h2>' in HTML  # round 1: the card carries admin-only itself (no :has() rule)
    assert re.search(r"\.card-wide \{ grid-column: 1 / -1; \}", CSS)
    assert '<h3 class="sub-h">Export</h3>' in HTML and '<h3 class="sub-h">Import</h3>' in HTML
    checklist = re.search(r"\.checklist \{([^}]*)\}", CSS).group(1)
    assert "grid-template-columns: repeat(auto-fill, minmax(150px, 1fr))" in checklist and "margin: 4px 0 14px" in checklist
    assert re.search(r"\.checklist label \{[^}]*cursor: pointer", CSS)
    for box in ("backup_sections_export", "backup_sections_import"):
        assert re.search(rf'<div class="toolbar checklist" id="{box}">', HTML)


def test_g2_fuel_cell_of_the_trips_table_has_a_minimum_width_so_rows_stay_low():
    rule = re.search(r"td\.txt:has\(\.fuel-est\) \{([^}]*)\}", CSS).group(1)
    assert re.search(r"min-width: 1[6-9]\dpx|min-width: 2\d\dpx", rule)


# ---- Round 1 corrections ----

def _rules_with(selector_part):
    """Selector lists of the page CSS whose rule mentions selector_part (rule text before the brace)."""
    return [m.group(1).strip() for m in re.finditer(r"([^{}]+)\{[^}]*\}", CSS) if selector_part in m.group(1)]


# Tiny sibling model: markFieldError really inserts its note with insertAdjacentElement("afterend"), the CSS combinator is then
# evaluated on the resulting sibling list (`+` = the next sibling only, `~` = any later sibling).
C1_SCENARIO = """
const siblings = [];
function makeEl(tag, cls) {
  const el = { tag, classes: new Set(cls), attrs: {}, id: "",
    classList: { add: c => el.classes.add(c), remove: c => el.classes.delete(c) },
    setAttribute(k, v) { el.attrs[k] = String(v); }, removeAttribute(k) { delete el.attrs[k]; }, getAttribute(k) { return k in el.attrs ? el.attrs[k] : null; },
    insertAdjacentElement(where, node) { siblings.splice(siblings.indexOf(el) + 1, 0, node); return node; },
    remove() { siblings.splice(siblings.indexOf(el), 1); } };
  return el;
}
const input = makeEl("input", ["file-native"]); input.id = "backup_import_file";
const label = makeEl("label", ["file-btn"]);
siblings.push(input, label);
const document = { activeElement: null, getElementById: id => id === "backup_import_file" ? input : null, createElement: tag => makeEl(tag, []) };
const fieldState = { marks: [] };
function selects(selectorText, target) {
  // only the shapes used for the picker: ".file-native[:focus-visible|.field-invalid] <+|~> .file-btn"
  const m = selectorText.match(/^\\.file-native(?::focus-visible|\\.field-invalid)\\s*([+~])\\s*\\.file-btn$/);
  if (!m) return false;
  const pos = siblings.indexOf(target), srcPos = siblings.indexOf(input);
  if (!target.classes.has("file-btn")) return false;
  return m[1] === "+" ? pos === srcPos + 1 : pos > srcPos;
}
"""


def _picker_rules():
    rules = _rules_with(".file-native:focus-visible") + _rules_with(".file-native.field-invalid")
    assert len(rules) == 2, rules
    return rules


@needs_node
def test_c1_error_mark_and_focus_ring_rules_reach_the_label_although_the_error_note_sits_between():
    rules = _picker_rules()
    out = run_node(C1_SCENARIO, ["markFieldError", "clearFieldMark"], f"""
      const rules = {json.dumps(rules)};
      const before = rules.map(r => selects(r, label));
      markFieldError("backup_import_file", "Vyber súbor.");
      const order = siblings.map(s => s.tag === "div" ? "note" : s.tag);
      const marked = {{ invalid: input.classes.has("field-invalid"), after: rules.map(r => selects(r, label)) }};
      clearFieldMark(fieldState.marks[0]);
      console.log(JSON.stringify({{ before, order, marked, cleared: input.classes.has("field-invalid"), orderAfter: siblings.map(s => s.tag) }}));
    """)
    assert out["order"] == ["input", "note", "label"]
    assert out["before"] == [True, True]            # no note yet: the label is reached
    assert out["marked"]["invalid"] is True
    assert out["marked"]["after"] == [True, True]   # note in between: still reached (fails with `+`)
    assert out["cleared"] is False and out["orderAfter"] == ["input", "label"]


@pytest.mark.parametrize("aid,expected", [
    ("s_logo_file", "Vybrať súbor: logo"),
    ("backup_import_file", "Vybrať súbor: záloha"),
    ("import_customers_file", "Vybrať súbor: CSV so zákazníkmi"),
])
def test_c2_file_input_accessible_name_starts_with_the_visible_label(aid, expected):
    tag = re.search(rf'<input id="{aid}"[^>]*/>', HTML).group(0)
    assert f'aria-label="{expected}"' in tag
    assert expected.startswith("Vybrať súbor")   # the visible label text of the button


@needs_node
@pytest.mark.parametrize("fid", FILE_INPUT_IDS)
@pytest.mark.parametrize("files,expected", [(["moj subor.csv"], "moj subor.csv"), ([], "Nevybraný súbor")])
def test_c4_change_event_of_each_file_input_updates_its_name_text(fid, files, expected):
    listener = re.search(r'^[ \t]*(document\.addEventListener\("change", event => \{ if \(event\.target && event\.target\.type === "file"\).*)$', inline_script_text(), re.M).group(1)
    out = run_node(FILE_STUBS + "const handlers = {}; document.addEventListener = (type, fn) => { handlers[type] = fn; };\n",
                   ["showPickedFileName"], f"""
      {listener}
      const names = {{ {", ".join(f'"{i}_name": {{ textContent: "Nevybraný súbor" }}' for i in FILE_INPUT_IDS)} }};
      Object.assign(nodes, names);
      const files = {json.dumps(files)}.map(name => ({{ name }}));
      handlers.change({{ target: {{ id: {json.dumps(fid)}, type: "file", files }} }});
      console.log(JSON.stringify({{ text: names[{json.dumps(fid + "_name")}].textContent, others: Object.values(names).filter(n => n.textContent !== "Nevybraný súbor").length }}));
    """)
    assert out["text"] == expected
    assert out["others"] == (1 if files else 0)


def test_c3_holidays_card_fills_the_row_when_the_settings_grid_has_two_columns():
    # 3 normal cards in a 2-column auto-fit grid leave an empty cell: 2 columns exist from 760 px, 3 columns from 1116 px viewport width
    assert re.search(r'<div class="card card-holidays">\s*<h2>Dni pracovného voľna</h2>', HTML)
    block = re.search(r"@media \(min-width: 760px\) and \(max-width: 1115px\)\s*\{\s*\.card-holidays\s*\{\s*grid-column: 1 / -1;\s*\}\s*\}", CSS)
    assert block
