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
