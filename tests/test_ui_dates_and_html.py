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
