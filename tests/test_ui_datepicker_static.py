"""0.9.0 date picker: static checks of the page text (markup, CSS scope, themes, safety rules of the component)."""
import re

import pytest

from ui_helpers import INDEX_HTML, extract_function, inline_script

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()
LICENSE = "/* Lucian UX/UI Prompt #431 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#431 */"
REGION = SCRIPT[SCRIPT.index("/* u431:begin */") : SCRIPT.index("/* u431:end */")]
CSS = HTML[HTML.index("/* u431:css-begin */") : HTML.index("/* u431:css-end */")]
DATE_IDS = ["holiday_date", "t_date", "t_date_to", "r_date", "edit_trip_date", "edit_trip_date_to", "edit_refuel_date"]


def test_license_line_stands_above_the_css_and_the_script():
    assert CSS.count(LICENSE) == 1 and REGION.count(LICENSE) == 1
    assert REGION.index(LICENSE) < REGION.index("const U431_TEXT")
    assert CSS.index(LICENSE) < CSS.index(".u431-real")


def test_every_date_input_of_the_page_is_one_of_the_seven_and_stays_type_date():
    tags = re.findall(r"<input\b[^>]*\bid=\"[^\"]+\"[^>]*\btype=\"date\"[^>]*>", HTML)   # comments mention a bare <input type="date">
    ids = [re.search(r'\bid="([^"]+)"', t).group(1) for t in tags]
    # the edit forms are template strings: ${...} stays in the value attribute
    assert sorted(ids) == sorted(DATE_IDS)


def test_all_component_css_selectors_are_u431_prefixed():
    body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    depth, buf, selectors = 0, "", []
    for ch in body:
        if ch == "{":
            if depth == 0 or buf.strip().startswith("@"):
                selectors.append(buf.strip())
            elif depth == 1 and buf.strip() not in ("from", "to"):
                selectors.append(buf.strip())
            depth += 1
            buf = ""
        elif ch == "}":
            depth -= 1
            buf = ""
        elif ch == ";" and depth > 0:
            buf = ""
        else:
            buf += ch
    assert selectors
    for sel in selectors:
        if sel.startswith("@"):
            continue
        for part in sel.split(","):
            assert part.strip().startswith(".u431"), f"selector outside the .u431 scope: {part.strip()}"


def test_no_global_css_is_touched():
    # the page's global rule for fields is still exactly the old one
    assert "input, select, button {\n        width: 100%; min-height: 44px;" in HTML
    assert not re.search(r"(^|\n)\s*(input|button|select|label|body|html)\s*\[?[^{\n]*u431", HTML)


def test_reduced_motion_rule_present_and_covers_animation_and_transition():
    rule = re.search(r"@media \(prefers-reduced-motion: reduce\) \{\s*\.u431[^{]*\{([^}]*)\}", CSS)
    assert rule, "no reduced-motion rule for .u431"
    assert "animation-duration" in rule.group(1) and "transition-duration" in rule.group(1)
    assert "matchMedia" in REGION and "prefers-reduced-motion: reduce" in REGION


def _tokens(block: str) -> dict:
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block))


@pytest.mark.parametrize("scope", ["light", "dark"])
def test_tokens_used_by_the_calendar_are_six_digit_hex_in_both_themes(scope):
    pattern = r":root\s*\{([^}]*)\}" if scope == "light" else r'body\[data-theme="dark"\]\s*\{([^}]*)\}'
    tokens = _tokens(re.search(pattern, HTML).group(1))
    mapping = _tokens(re.search(r"\.u431 \{([^}]*)\}", CSS).group(1))
    used = {m for value in mapping.values() for m in re.findall(r"var\((--[\w-]+)\)", value)}
    assert {"--card", "--panel", "--group", "--ink", "--muted", "--field-line", "--accent", "--accent-ink", "--ring"} <= used
    for name in used:
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", tokens[name].strip()), f"{scope}: {name} = {tokens[name]}"


def test_component_builds_no_markup_from_values():
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function", REGION)
    assert not re.search(r"alert\(|confirm\(|prompt\(", REGION)


def test_component_uses_local_dates_only_and_loads_nothing_from_the_network():
    assert not re.search(r"toISOString|toUTCString|Date\.parse|new Date\(\s*[\"'`]|new Date\(\s*\w+\s*\)", REGION.replace("new Date()", ""))
    stripped = REGION.replace("http://www.w3.org/2000/svg", "")
    assert not re.search(r"https?://", stripped.replace(LICENSE, ""))
    assert not re.search(r"fetch\(|XMLHttpRequest|@import|@font-face|<link|\burl\(", REGION + CSS)


def test_popover_stacks_above_the_dialogs_but_below_the_login_card():
    pop = int(re.search(r"\.u431-pop \{[^}]*z-index: (\d+)", CSS).group(1))
    modal = int(re.search(r"\.modal \{[^}]*z-index: (\d+)", HTML, re.S).group(1))
    login = int(re.search(r"\.login-view \{[^}]*z-index: (\d+)", HTML).group(1))
    assert modal < pop < login


def test_form_dialog_enhances_its_fields_before_the_first_focus():
    body = extract_function(SCRIPT, "openFormModal")
    assert body.index("editModalBody.innerHTML = html") < body.index("enhanceDateFields(editModalBody)") < body.index(".focus()")


def test_one_enhancer_no_per_field_code():
    assert len(re.findall(r"function enhanceDateFields\(", SCRIPT)) == 1
    for field_id in DATE_IDS:
        assert field_id not in REGION, f"{field_id} must not be named in the component"


def test_day_buttons_are_built_with_dom_calls_and_slovak_labels():
    for text in ["Predchádzajúci mesiac", "Nasledujúci mesiac", "Dátumy", "Zadaj dátum ako 3.12.2026"]:
        assert text in REGION
    assert "createElement(tag)" in REGION and "textContent" in REGION
