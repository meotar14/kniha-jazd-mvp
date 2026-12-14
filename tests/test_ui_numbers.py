"""Display-only number rules of the page: table cells and the generation result sentence (run under node)."""
from test_ui_dates_and_html import TABLE_FUNCS, TABLE_STUBS
from ui_helpers import needs_node, run_node


@needs_node
def test_table_cells_show_a_decimal_comma_only_for_non_integer_numbers():
    out = run_node(
        TABLE_STUBS,
        TABLE_FUNCS,
        """
        const html = tableHtml(["a", "b", "c", "d"], [{ id: 1, a: 12.5, b: 12, c: "12.5", d: 1.499 }], null, null);
        console.log(JSON.stringify({ cells: html.match(/<td[^>]*>[^<]*<\\/td>/g) }));
        """,
    )
    assert out["cells"] == ["<td>12,5</td>", "<td>12</td>", "<td>12.5</td>", "<td>1,499</td>"]


@needs_node
def test_generation_result_sentence_declines_trips_and_uses_a_decimal_comma():
    out = run_node(
        "",
        ["formatNumberSk", "tripsWord", "prettyLog"],
        """
        const mk = n => prettyLog({ generated_trips: n, generated_km: 612.4, recorded_service_km: 100, hidden_private_km: 10.5, total_km_including_private: 700, target_km: 700 });
        console.log(JSON.stringify([1, 3, 5].map(mk)));
        """,
    )
    assert out[0].startswith("Generovanie hotové: 1 jazda, 612,4\u00a0služobných km.")
    assert out[1].startswith("Generovanie hotové: 3 jazdy, 612,4\u00a0služobných km.")
    assert out[2].startswith("Generovanie hotové: 5 jázd, 612,4\u00a0služobných km.")
    assert out[0].endswith("Súkromné km: 10,5. Spolu do plánu: 700/700\u00a0km.")


def test_display_strings_keep_a_number_and_its_unit_together():
    """A number and its unit (km, l, €, %, l/100 km) are joined by a no-break space in the page's visible strings."""
    import re

    from ui_helpers import INDEX_HTML

    code = [ln for ln in INDEX_HTML.read_text(encoding="utf-8").split("\n") if not ln.strip().startswith(("//", "<!--"))]
    text = "\n".join(code)
    assert not re.findall(r"\} (?:km|l|€|%)(?![\wá-žÁ-Ž])", text)      # "${value} km" with an ordinary space
    assert not re.findall(r"\d (?:km|l|€|%)(?![\wá-žÁ-Ž])", text)       # "10 %", "0 km" in literal text
    assert "100 km" not in text                                          # "l/100 km"
    assert "10&nbsp;% súkromných km" in text and "l/100&nbsp;km" in text


@needs_node
def test_km_and_refuel_row_use_no_break_spaces():
    out = run_node("", ["formatNumberSk", "formatKmSk"], "console.log(JSON.stringify([formatKmSk(96.5), formatKmSk(1240)]))")
    assert out == ["96,5 km", "1 240 km"]


@needs_node
def test_page_plural_helpers_follow_the_slovak_rule_for_compound_numerals():
    """1 -> singular, 2 to 4 -> few, everything else (0, 5+, 11 to 14, 21, 22, 24, 101 ...) -> genitive plural."""
    out = run_node(
        "",
        ["tripsWord", "recordsWord"],
        """
        const ns = [0, 1, 2, 3, 4, 5, 11, 12, 14, 21, 22, 24, 25, 32, 101, 102];
        console.log(JSON.stringify({ trips: ns.map(tripsWord), records: ns.map(recordsWord) }));
        """,
    )
    ns = [0, 1, 2, 3, 4, 5, 11, 12, 14, 21, 22, 24, 25, 32, 101, 102]
    pick = lambda n, one, few, many: one if n == 1 else few if 2 <= n <= 4 else many
    assert out["trips"] == [pick(n, "jazda", "jazdy", "jázd") for n in ns]
    assert out["records"] == [pick(n, "záznam", "záznamy", "záznamov") for n in ns]


@needs_node
def test_generation_sentence_for_22_trips_says_jazd():
    out = run_node(
        "",
        ["formatNumberSk", "tripsWord", "prettyLog"],
        """console.log(JSON.stringify(prettyLog({ generated_trips: 22, generated_km: 600, recorded_service_km: 100, hidden_private_km: 10, total_km_including_private: 700, target_km: 700 })));""",
    )
    assert out.startswith("Generovanie hotové: 22 jázd, ")
