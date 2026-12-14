"""Release 2 frontend items 9-11, checked under node on functions cut out of app/static/index.html.
NO browser run: nothing here renders the page or clicks anything."""
import pytest

from ui_helpers import needs_node, run_node

pytestmark = needs_node


def _run(funcs, scenario, stubs=""):
    return run_node(stubs, funcs, scenario)


# ---- item 9: doubled-backslash regexes -----------------------------------------------------------------------------

FORMAT_CASES = [
    ("2026-12-13", "13.12.2026"),
    ("2026-01-02", "02.01.2026"),
    ("2026-12-13T08:30:00", "13.12.2026"),
    ("", ""),
    (None, None),
    ("garbage", "garbage"),
    ("13.12.2026", "13.12.2026"),  # already Slovak: unchanged
]


@pytest.mark.parametrize("value,expected", FORMAT_CASES)
def test_item9_format_date_sk(value, expected):
    import json

    out = _run(["formatDateSk"], f"console.log(JSON.stringify({{r: formatDateSk({json.dumps(value)})}}));")
    assert out["r"] == expected


NORMALIZE_CASES = [
    ("13.12.2026", "2026-12-13"),
    ("13. 12. 2026", "2026-12-13"),
    ("2026-12-13", "2026-12-13"),
    ("1.2.2026", "2026-02-01"),
    ("01.02.2026", "2026-02-01"),
    ("", ""),
    ("garbage", "garbage"),
    ("32.13", "32.13"),
]


@pytest.mark.parametrize("value,expected", NORMALIZE_CASES)
def test_item9_normalize_date_for_api(value, expected):
    import json

    out = _run(["normalizeDateForApi"], f"console.log(JSON.stringify({{r: normalizeDateForApi({json.dumps(value)})}}));")
    assert out["r"] == expected


# ---- item 10: tableHtml escapes cell text -------------------------------------------------------------------------

TABLE_STUBS = """
const selectedIds = { customers: new Set([1]) };
"""
TABLE_FUNCS = ["escapeAttr", "esc", "formatDateSk", "formatGeneratedPill", "formatPrivatePill", "tableHtml"]
EVIL = ['<img src=x onerror=alert(1)>', '"><script>alert(2)</script>', "x' onmouseover='alert(3)", "<svg/onload=alert(4)>"]


def test_item10_cell_text_is_escaped():
    import json

    out = _run(
        TABLE_FUNCS,
        f"""
        const evil = {json.dumps(EVIL)};
        const rows = [{{ id: 1, name: evil[0], address: evil[1], note: evil[2], extra: evil[3], n: 5, ok: true, updated_at: "2026-12-13T10:00:00" }}];
        const html = tableHtml(["id", "name", "address", "note", "extra", "n", "ok", "updated_at"], rows, null, "customers");
        console.log(JSON.stringify({{ html }}));
        """,
        TABLE_STUBS,
    )
    html = out["html"]
    assert "<img" not in html and "<script" not in html and "<svg" not in html, html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "13.12.2026" in html and ">áno<" in html and ">5<" in html  # normal cells still render


def test_item10_header_text_is_escaped_too():
    out = _run(TABLE_FUNCS, """console.log(JSON.stringify({ html: tableHtml(["<img src=x>"], [{ id: 1 }], null, null) }));""", TABLE_STUBS)
    assert "<img" not in out["html"]


def test_item10_cells_that_carry_markup_on_purpose_keep_working():
    """Markup on purpose: the generated/is_private pills, the per-row action buttons and the select checkbox."""
    out = _run(
        TABLE_FUNCS,
        """
        const rows = [{ id: 7, generated: true, is_private: true }, { id: 8, generated: false, is_private: false }];
        const html = tableHtml(["generated", "is_private"], rows, r => `<button class='btn-small' onclick='editTrip(${r.id})'>Upraviť</button>`, "customers");
        console.log(JSON.stringify({ html }));
        """,
        TABLE_STUBS,
    )
    html = out["html"]
    assert '<span class="pill generated">auto</span>' in html and '<span class="pill manual">manual</span>' in html
    assert '<span class="pill private">súkromná</span>' in html
    assert "<button class='btn-small' onclick='editTrip(7)'>Upraviť</button>" in html
    assert "type='checkbox'" in html and "data-id='7'" in html


def test_item10_empty_table_is_unchanged():
    out = _run(TABLE_FUNCS, """console.log(JSON.stringify({ html: tableHtml(["id"], [], null, null) }));""", TABLE_STUBS)
    assert "Ziadne data" in out["html"]
