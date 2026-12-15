"""0.7.0 integration: the page (header cells, delimiter vote) and the server (delimiter vote, field names) must read the
SAME header line the same way, otherwise the column the user picks in the page is not found by the server.
Page side: the real csvHeaderOptions from index.html run in node (one probe line added to read the delimiter it votes).
Server side: the real import_customers_csv through the endpoint (csv.DictReader is wrapped only to record what it was given)."""
import csv
import html as htmllib
import json
import re

import pytest

from app import main
from ui_helpers import extract_function, inline_script, needs_node, run_node

CASES = {
    "plain comma": 'name,address,distance_km',
    "plain semicolon": 'name;address;distance_km',
    "quoted comma, semicolon real": '"Názov, s.r.o.";Adresa;distance_km',
    "quoted commas tie 2:2": '"Názov, s.r.o.";"Adresa, mesto";distance_km',
    "quoted semicolon, comma real": '"a;b;c;d",e,f',
    "doubled quote": '"say ""hi""",b,c',
    "doubled quote with delimiter": '"x "", y",b;c',
    "quote in the middle": 'ab"c,d"e,f',
    "quote in the middle tie": 'ab"c,d"e;f',
    "text after closing quote": '"Name, x" ,b,c',
    "text after closing quote semicolon": '"Name; x"y;b',
    "quote after leading space": '  "a",b,c',
    "tab separated": 'name\taddress\tdistance_km',
    "comma and tab": 'name,address\tx',
    "semicolon wins by count": 'a;b;c,d',
    "comma wins by count": 'a,b,c;d',
    "tie": 'a,b;c',
    "one column": 'name',
    "unterminated quote later": 'a,"b;c;d',
    "empty trailing cell": 'name;address;',
    "BOM": '﻿name;address',
}


def _page(header):
    src = extract_function(inline_script(), "csvHeaderOptions")
    probe = 'const cols = split(semicolons > commas ? ";" : ",");'
    assert probe in src, "the page's delimiter line changed: update this test"
    patched = src.replace(probe, 'globalThis.__d = semicolons > commas ? ";" : ","; const cols = split(globalThis.__d);')
    out = run_node(patched + "\n", ["escapeAttr", "esc"],
                   f"const h = csvHeaderOptions({json.dumps(header)}); console.log(JSON.stringify({{ html: h, d: globalThis.__d ?? null }}));")
    cells = [htmllib.unescape(v) for v in re.findall(r'<option value="([^"]*)">', out["html"])]
    return out["d"], cells


@pytest.fixture
def server(client, seed, monkeypatch):
    seen = {}
    real = csv.DictReader

    def spy(*a, **kw):
        r = real(*a, **kw)
        seen["delimiter"] = kw.get("delimiter", ",")
        seen["fields"] = list(r.fieldnames or [])
        return r

    monkeypatch.setattr(main.csv, "DictReader", spy)

    def run(header):
        seen.clear()
        content = (header + "\nx,y,1\n").encode("utf-8")
        client.post("/customers/import-csv", files={"file": ("c.csv", content, "text/csv")})
        return seen.get("delimiter"), seen.get("fields")
    return run


@needs_node
@pytest.mark.parametrize("name", list(CASES))
def test_page_and_server_read_the_same_header_the_same_way(name, server):
    header = CASES[name]
    page_delim, page_cells = _page(header)
    srv_delim, srv_fields = server(header)
    srv_cells = list(srv_fields)
    while srv_cells and srv_cells[-1].strip() == "":   # the page drops empty trailing cells
        srv_cells.pop()
    srv_cells = [c.lstrip("﻿") for c in srv_cells]
    assert page_delim == srv_delim, (header, page_delim, srv_delim)
    assert page_cells == srv_cells, (header, page_cells, srv_cells)   # the "automatic detection" option uses single quotes and is not matched


@needs_node
def test_known_difference_unterminated_quote_in_the_header_swallows_the_next_line_on_the_server(server):
    """FINDING (not fixed, malformed file): with an unterminated quote in the header the server's csv reader runs on into the
    data lines, so its first header cell contains them, while the page shows only the first line. Same delimiter, different cell.
    The server cannot match any column the page offers, so the import ends in a 400 and nothing is written."""
    header = '"name,address;x'
    page_delim, page_cells = _page(header)
    srv_delim, srv_fields = server(header)
    assert page_delim == srv_delim == ","
    assert page_cells == ["name,address;x"]
    assert srv_fields == ["name,address;x\nx,y,1\n"]
