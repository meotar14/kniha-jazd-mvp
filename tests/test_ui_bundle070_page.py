"""0.7.0 page stream: CSV header rule like Python csv, ... (node-based, no browser, invented data)."""
import csv
import html as htmllib
import io
import json
import re

import pytest

from ui_helpers import needs_node, run_node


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
    assert re.search(r"\.file-native:focus-visible \+ \.file-btn\s*\{[^}]*outline", css)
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
    assert '<div class="card card-wide">\n            <h2>Záloha a obnova</h2>' in HTML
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
