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
    assert out[0].startswith("Generovanie hotové: 1 jazda, 612,4 služobných km.")
    assert out[1].startswith("Generovanie hotové: 3 jazdy, 612,4 služobných km.")
    assert out[2].startswith("Generovanie hotové: 5 jázd, 612,4 služobných km.")
    assert out[0].endswith("Súkromné km: 10,5. Spolu do plánu: 700/700 km.")
