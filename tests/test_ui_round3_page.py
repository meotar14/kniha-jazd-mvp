"""0.7.0 round 3 page fixes: the customer CSV import shows the reasons (K22), the Export help texts are true (node, no browser)."""
import json
import re

from ui_helpers import INDEX_HTML, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
COUNTS = "Import dokončený: vytvorené 3, aktualizované 1, chybné 2."


def _pretty(data):
    out = run_node("", ["tripsWord", "formatNumberSk", "prettyLog", "plainMessage"],
                   f"const d = {json.dumps(data)}; console.log(JSON.stringify({{ p: prettyLog(d), m: plainMessage(d) }}));")
    assert out["p"] == out["m"]   # the screen-reader text is the same sentence
    return out["p"]


def _result(errors=None, **extra):
    d = {"created": 3, "updated": 1, "failed": 2, "detected_columns": ["a"], "used_mapping": {}}
    if errors is not None:
        d["errors"] = errors
    d.update(extra)
    return d


@needs_node
def test_import_without_errors_keeps_the_counts_sentence_only():
    assert _pretty(_result([])) == COUNTS
    assert _pretty(_result()) == COUNTS


@needs_node
def test_import_with_one_error_names_the_row_and_the_reason():
    text = _pretty(_result([{"row": 3, "reason": "chýba názov alebo adresa"}]))
    assert text == COUNTS + " Riadky s problémom: riadok 3: chýba názov alebo adresa."


@needs_node
def test_import_with_seven_errors_shows_five_and_counts_the_rest():
    errors = [{"row": i + 2, "reason": f"dôvod {i}"} for i in range(7)]
    text = _pretty(_result(errors))
    assert text == (COUNTS + " Riadky s problémom: riadok 2: dôvod 0; riadok 3: dôvod 1; riadok 4: dôvod 2; riadok 5: dôvod 3; riadok 6: dôvod 4 a ďalších 2.")


@needs_node
def test_import_error_without_a_row_has_no_row_prefix():
    text = _pretty(_result([{"reason": "neznámy dôvod"}, {"row": 9, "reason": "x"}]))
    assert text == COUNTS + " Riadky s problémom: neznámy dôvod; riadok 9: x."


@needs_node
def test_import_reason_with_markup_stays_plain_text_and_the_page_uses_textcontent():
    text = _pretty(_result([{"row": 4, "reason": "neplatná vzdialenosť: <b>x</b>"}]))
    assert "riadok 4: neplatná vzdialenosť: <b>x</b>" in text
    assert "out.textContent = prettyLog(data)" in HTML


def test_export_help_texts_say_plan_for_csv_and_whole_year_for_excel():
    assert re.search(r'downloadTripsCsv\(event\)">Jazdy plánu \(CSV\)</button><p class="muted">Všetky jazdy vybraného plánu\.</p>', HTML)
    assert re.search(r'downloadTripsXlsx\(event\)">Jazdy plánu \(Excel\)</button><p class="muted">Celý rok vozidla: hárky všetkých mesiacov, vyplnené sú mesiace s plánom\.</p>', HTML)
