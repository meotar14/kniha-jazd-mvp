"""0.9.0 round 4d: the print-date label above the date (W1) and three more whole-word labels (W2). Invented strings only."""
import pytest

from app import receipts as R
from test_r4c import FUEL, clean, codes, run


def ambiguous(d):
    return d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check" and "date_ambiguous" in codes(d)


TWO_COL = "Dátum tlače\n16.12.2026\nDátum predaja\n10.12.2026\n"


def test_w1_two_column_layout_print_date_is_ambiguous_and_sale_date_is_fine():
    assert ambiguous(run(TWO_COL + FUEL, date_text="16.12.2026"))
    assert clean(run(TWO_COL + FUEL, date_text="10.12.2026"))


@pytest.mark.parametrize("page,date_text", [("Splatnosť:\n17.12.2026\n", "17.12.2026"), ("Fälligkeit\n17.12.2026\n", "17.12.2026"),
                                             ("Due date\n17.12.2026\n", "17.12.2026"), ("Druckdatum\n16.12.2026\n", "16.12.2026"),
                                             ("Gedruckt am:\n16.12.2026\n", "16.12.2026"), ("Printed\n16.12.2026\n", "16.12.2026"),
                                             ("Dátum tlače:\n • 16.12.2026\n", "16.12.2026")])
def test_w1_a_label_only_line_above_makes_the_date_ambiguous(page, date_text):
    assert ambiguous(run(page + FUEL, date_text=date_text))


@pytest.mark.parametrize("page", ["Dátum tlače\nDátum predaja 03.12.2026\n", "Zmena\n03.12.2026\n", "Shift\n03.12.2026\n", "Schicht\n03.12.2026\n",
                                  "Printed on recycled paper\n03.12.2026\n", "Predaj tlače\n03.12.2026\n", "Dátum tlače 15.12.2026\nDátum predaja\n03.12.2026\n"])
def test_w1_w2_honest_pages_stay_ok(page):
    assert clean(run(page + FUEL))


@pytest.mark.parametrize("page,date_text", [("Druckdatum 16.12.2026\n", "16.12.2026"), ("Gedruckt am 16.12.2026\n", "16.12.2026"),
                                             ("Printed 16.12.2026\n", "16.12.2026")])
def test_w2_the_three_new_labels_on_the_date_line(page, date_text):
    assert ambiguous(run(page + FUEL, date_text=date_text))


@pytest.mark.parametrize("word", ["Druckdatums", "Gedruckte", "Printedx", "Reprinted"])
def test_w2_the_new_labels_are_whole_words(word):
    assert clean(run(f"{word}\n03.12.2026\n" + FUEL))
