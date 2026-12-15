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
