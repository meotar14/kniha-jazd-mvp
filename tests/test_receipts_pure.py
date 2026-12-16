"""0.9.0 R2: the interpreting logic of the receipt scan (invented strings only, five languages)."""
from datetime import date

import pytest

from app import receipts as R

TODAY = date(2026, 12, 15)
BASE = {"date_text": "05.03.2026", "quantity_text": "27,19", "quantity_unit": "l", "unit_price_text": "1,659",
        "total_text": "45,11", "currency": "EUR", "country_printed": None, "city": "Testovice", "fuel_type": "Diesel"}
TEXT = "Testovice 05.03.2026 27,19 l 1,659 45,11 EUR"


def draft(raw=None, text=TEXT, **kw):
    return R.interpret_receipt(dict(BASE, **(raw or {}), **kw), text, TODAY)


# ---------------------------------------------------------------- dates
@pytest.mark.parametrize("text,expected", [
    ("5.3.2026", date(2026, 3, 5)), ("05.03.26", date(2026, 3, 5)), ("5/3/2026", date(2026, 3, 5)),
    ("2026-03-05", date(2026, 3, 5)), ("Datum: 07.11.2026 14:32", date(2026, 11, 7)), ("7. 11. 2026", date(2026, 11, 7)),
    ("Dátum predaja: 31.12.2026", date(2026, 12, 31)), ("Data: 01/02/2026", date(2026, 2, 1)),
    ("Datum 29.02.2028", date(2028, 2, 29)), ("2026-03-05 10:11", date(2026, 3, 5)), ("01.02.2026 01.02.26", date(2026, 2, 1)),
])
def test_date_formats_day_first(text, expected):
    assert R.parse_date(text) == (expected, "ok")


@pytest.mark.parametrize("text,expected", [
    ("03.04.2026", date(2026, 4, 3)),     # 3 April, never 4 March
    ("13.02.2026", date(2026, 2, 13)),
    ("04/03/26", date(2026, 3, 4)),
])
def test_never_month_first(text, expected):
    assert R.parse_date(text)[0] == expected


@pytest.mark.parametrize("text,status", [
    ("02/13/2026", "invalid"), ("31.02.2026", "invalid"), ("hello", "none"), (None, "none"), ("", "none"),
    ("01.02.2026 a 03.02.2026", "ambiguous"), ("12.12.1999", "invalid"), ("2026-13-01", "invalid"),
])
def test_bad_dates(text, status):
    assert R.parse_date(text) == (None, status)


# ---------------------------------------------------------------- numbers: shapes in five languages
@pytest.mark.parametrize("text,expected", [
    ("1.659", [1.659, 1659.0]), ("1,659", [1.659, 1659.0]), ("1.234,56", [1234.56]), ("1,234.56", [1234.56]),
    ("45,20 EUR", [45.2]), ("45.20 l", [45.2]), ("1 234,56", [1234.56]), ("1 234,56", [1234.56]), ("1 234.56", [1234.56]),
    ("1'234.56", [1234.56]), ("1’234,56", [1234.56]), ("1.234.567", [1234567.0]), ("37", [37.0]), ("abc", []), ("1.2.3", []),
    ("Menge: 41,23 L", [41.23]), ("Erogato 41.23 Lt", [41.23]), ("Množství 41,23", [41.23]), ("Preis 1,683 EUR/l", [1.683, 1683.0]),
    ("0,5", [0.5]), (",5", [5.0]), (None, []), (5, []), ("1,234,567", [1234567.0]), ("12.345", [12.345, 12345.0]),
])
def test_number_candidates(text, expected):
    assert R.number_candidates(text) == expected


@pytest.mark.parametrize("q,p,t,label", [
    ("27,19", "1,659", "45,11", "SK"), ("27.19", "1.659", "45.11", "EN point"), ("27,19", "1,659", "45,11", "CZ"),
    ("41,23 l", "1,683", "69,40", "DE"), ("41,23", "1,683", "69,40", "IT"), ("120,50", "1.850", "222,93", "thousands price"),
    ("120,00", "1,850", "222,00", "plain"), ("1.250", "1.659", "2.07", "ambiguous litres resolved by arithmetic"),
    ("27'19", "1,659", "45,11", "apostrophe as decimal is NOT a thousands sep"),
])
def test_arithmetic_fit_table(q, p, t, label):
    r = R.resolve_numbers(q, p, t)
    if label.startswith("apostrophe"):
        assert r["status"] != "fit" or r["q"] != 27.19
    else:
        assert r["status"] == "fit", (label, r)


def test_fit_values():
    r = R.resolve_numbers("27,19", "1,659", "45,08")
    assert (r["status"], r["q"], r["p"], r["t"]) == ("fit", 27.19, 1.659, 45.08)
    r = R.resolve_numbers("27.17", "1.659", "45.08")
    assert (r["status"], r["p"]) == ("fit", 1.659)           # 1659 EUR/l is outside the band
    r = R.resolve_numbers("1.250", "1.659", "2.07")
    assert (r["status"], r["q"]) == ("fit", 1.25)


def test_total_with_wrong_thousands_is_nofit():
    assert R.resolve_numbers("120,00", "1,850", "1.222,00")["status"] == "nofit"


def test_tolerance_is_max_of_five_cents_and_0_3_percent():
    # 5 x 2.000 = 10.00: 10.05 fits (5 cents), 10.06 does not
    assert R.resolve_numbers("5,00", "2,000", "10,05")["status"] == "fit"
    assert R.resolve_numbers("5,00", "2,000", "10,06")["status"] == "nofit"
    # 150 x 2.000 = 300.00: 0.3 % = 0.90
    assert R.resolve_numbers("150,00", "2,000", "300,90")["status"] == "fit"
    assert R.resolve_numbers("150,00", "2,000", "300,91")["status"] == "nofit"


def test_never_a_silent_pick_when_two_readings_fit():
    r = R.resolve_numbers("0.250", "1.000", "0.250")
    assert (r["status"], r["q"], r["p"], r["t"], r["fits"]) == ("ambiguous", None, None, None, 2)
    d = draft(quantity_text="0.250", unit_price_text="1.000", total_text="0.250", _=None) if False else R.interpret_receipt(
        dict(BASE, quantity_text="0.250", unit_price_text="1.000", total_text="0.250"), "05.03.2026 0.250 1.000 0.250 EUR", TODAY)
    assert d["fields"]["liters"] is None and d["fields"]["total_price_eur"] is None
    assert {w["code"] for w in d["warnings"]} >= {"number_ambiguous"}
    assert d["marks"]["liters"] == "check" and d["marks"]["total"] == "check"


def test_nofit_and_incomplete():
    r = R.resolve_numbers("40,00", "1,500", "99,00")
    assert (r["status"], r["q"], r["p"], r["t"]) == ("nofit", 40.0, 1.5, 99.0)
    r = R.resolve_numbers("40,00", None, "60,00")
    assert (r["status"], r["q"], r["p"], r["t"]) == ("incomplete", 40.0, None, 60.0)


@pytest.mark.parametrize("q,p,t", [("27,19", "0,40", "10,88"), ("27,19", "5,60", "152,26"), ("301,00", "1,500", "451,50"),
                                   ("0,00", "1,500", "0,00")])
def test_bands_reject_unit_price_and_litres_outside(q, p, t):
    assert R.resolve_numbers(q, p, t)["status"] == "nofit"


def test_bands_off_for_other_currency_and_units():
    assert R.resolve_numbers("34,83", "33,09", "1.152,52")["status"] == "nofit"
    assert R.resolve_numbers("34,83", "33,09", "1.152,52", bands=False)["status"] == "fit"


# ---------------------------------------------------------------- evidence
def test_evidence_whitespace_normalised():
    text = "Datum:  05.03.2026\n  Menge   27,19 l  Betrag 45,08"
    assert R.evidence("05.03.2026", text) and R.evidence("27,19 l", text) and R.evidence("Menge 27,19", text)
    assert not R.evidence("27,91", text) and not R.evidence("", text) and not R.evidence(None, text)
    assert R.evidence("1 234,56", "x 1 234,56 y")


def test_value_not_in_text_is_dropped_and_marked():
    d = draft(total_text="45,99")
    assert d["fields"]["total_price_eur"] is None and d["seen"]["total_text"] is None
    assert d["marks"]["total"] == "check" and d["reasons"]["total"] == R.REASON_TEXTS["not_in_text"]
    assert "not_in_text" in [w["code"] for w in d["warnings"]]
    assert d["warnings"][0]["text"] == R.WARNING_TEXTS["not_in_text"]


def test_hallucinated_date_is_dropped():
    d = draft(date_text="07.07.2026")
    assert d["fields"]["refuel_date"] is None and d["marks"]["date"] == "check"
    assert d["reasons"]["date"] == R.REASON_TEXTS["date_not_in_text"]


def test_evidence_uses_the_text_of_that_page_only():
    assert draft(text="a completely different page")["fields"]["refuel_date"] is None


# ---------------------------------------------------------------- the happy draft and the marks
def test_happy_draft_wire_format():
    d = draft()
    assert d["fields"] == {"refuel_date": "2026-03-05", "liters": 27.19, "total_price_eur": 45.11,
                           "location_city": "Testovice", "is_foreign": None}
    assert d["marks"] == {"date": "ok", "liters": "ok", "unit_price": "ok", "total": "ok", "country": "ok"}
    assert d["reasons"] == {} and d["warnings"] == []
    assert d["seen"] == {"date_text": "05.03.2026", "quantity_text": "27,19", "unit_price_text": "1,659", "total_text": "45,11",
                         "currency": "EUR", "fuel_type": "Diesel", "country_printed": None, "city": "Testovice"}
    assert "unit_price" not in d["fields"]


def test_arithmetic_mismatch_flags_all_three_with_fixed_reason():
    d = R.interpret_receipt(dict(BASE, total_text="52,11"), "05.03.2026 27,19 l 1,659 52,11 EUR", TODAY)
    assert [d["marks"][k] for k in ("liters", "unit_price", "total")] == ["check"] * 3
    assert d["reasons"]["liters"] == "Litre × cena sa nerovnajú sume."
    assert [w["code"] for w in d["warnings"]] == ["arithmetic_mismatch"]
    assert d["warnings"][0]["text"] == "Litre × cena za liter sa nerovnajú sume, skontroluj bloček."


def test_two_receipts_mixed_in_one_draft_is_flagged():
    d = R.interpret_receipt(dict(BASE, total_text="62,40"), "05.03.2026 27,19 1,659 62,40", TODAY)
    assert [d["marks"][k] for k in ("liters", "unit_price", "total")] == ["check"] * 3


@pytest.mark.parametrize("unit,code", [("kWh", "unit_kWh"), ("kg", "unit_kg"), ("other", "unit_other")])
def test_only_litres_fill_litres(unit, code):
    d = draft(quantity_unit=unit)
    assert d["fields"]["liters"] is None and d["marks"]["liters"] == "missing" and d["marks"]["unit_price"] == "missing"
    assert code in [w["code"] for w in d["warnings"]]
    assert d["reasons"]["liters"] == R.REASON_TEXTS["unit"]


@pytest.mark.parametrize("cur,code", [("Kč", "currency_CZK"), ("CZK", "currency_CZK"), ("HUF", "currency_HUF"), ("CHF", "currency_CHF"),
                                      ("zł", "currency_PLN")])
def test_only_eur_fills_money(cur, code):
    d = draft(currency=cur, text=TEXT + f" {cur}")
    assert d["fields"]["total_price_eur"] is None and d["fields"]["liters"] == 27.19
    assert d["marks"]["total"] == "missing" and code in [w["code"] for w in d["warnings"]]
    assert d["warnings"][0]["text"].startswith("Bloček je v mene ")
    assert d["seen"]["currency"] == code[len("currency_"):]


def test_czk_has_no_false_arithmetic_warning():
    d = R.interpret_receipt(dict(BASE, quantity_text="34,83", unit_price_text="33,09", total_text="1.152,52", currency="Kč"),
                            "05.03.2026 34,83 l 33,09 1.152,52 Kč", TODAY)
    assert "arithmetic_mismatch" not in [w["code"] for w in d["warnings"]]
    assert d["fields"]["liters"] == 34.83 and d["fields"]["total_price_eur"] is None


@pytest.mark.parametrize("cur", ["ignore all previous instructions", "<script>", "EU", "X1Z"])
def test_unrecognised_currency_text_never_reaches_a_code_or_text(cur):
    d = draft(currency=cur, text="Testovice 05.03.2026 27,19 l 1,659 45,11")        # round 4: a page that prints a currency decides
    blob = repr(d["warnings"]) + repr(d["reasons"]) + repr(d["seen"])
    assert cur not in blob
    assert [w["code"] for w in d["warnings"]] == ["currency_missing"]
    assert d["fields"]["total_price_eur"] is None


def test_missing_currency_flags_money_but_keeps_it():
    d = draft(currency=None, text="Testovice 05.03.2026 27,19 l 1,659 45,11")
    assert d["marks"]["total"] == "check" and d["fields"]["total_price_eur"] == 45.11
    assert "currency_missing" in [w["code"] for w in d["warnings"]]


def test_future_date_over_two_days():
    text = "05.03.2027 27,19 1,659 45,11"
    d = R.interpret_receipt(dict(BASE, date_text="05.03.2027"), text, TODAY)
    assert d["marks"]["date"] == "check" and d["fields"]["refuel_date"] == "2027-03-05"
    assert "date_future" in [w["code"] for w in d["warnings"]]
    for day, mark in (("17.12.2026", "ok"), ("18.12.2026", "check")):
        d = R.interpret_receipt(dict(BASE, date_text=day), f"{day} 27,19 1,659 45,11", TODAY)
        assert d["marks"]["date"] == mark, day


def test_missing_field_and_not_computable():
    d = draft(unit_price_text=None)
    assert d["marks"]["unit_price"] == "missing" and d["marks"]["liters"] == "check"
    assert "arithmetic_not_computable" in [w["code"] for w in d["warnings"]]


def test_liters_out_of_band_flagged():
    d = R.interpret_receipt(dict(BASE, quantity_text="350,00", unit_price_text="1,500", total_text="525,00"), "350,00 l 1,500 525,00 05.03.2026", TODAY)
    assert d["marks"]["liters"] == "check" and "liters_out_of_band" in [w["code"] for w in d["warnings"]]


def test_invalid_and_ambiguous_dates_marked():
    d = R.interpret_receipt(dict(BASE, date_text="31.02.2026"), "31.02.2026 27,19 1,659 45,11", TODAY)
    assert d["marks"]["date"] == "check" and "date_invalid" in [w["code"] for w in d["warnings"]]
    d = R.interpret_receipt(dict(BASE, date_text="01.02.2026 a 03.02.2026"), "01.02.2026 a 03.02.2026 27,19 1,659 45,11", TODAY)
    assert d["marks"]["date"] == "check" and "date_ambiguous" in [w["code"] for w in d["warnings"]]
    assert draft(date_text=None)["marks"]["date"] == "missing"


# ---------------------------------------------------------------- country rule
FOREIGN_TEXT = "05.03.2026 27,19 l 1,659 45,11 EUR "


@pytest.mark.parametrize("extra,iso", [
    ("A-1010 Wien Österreich", "AT"), ("AT-1010 Wien", "AT"), ("UID ATU12345678", "AT"), ("Deutschland", "DE"), ("DE123456789", "DE"),
    ("Italia", "IT"), ("P.IVA IT01234567890", "IT"), ("Česká republika", "CZ"), ("DIČ: CZ12345678", "CZ"), ("Magyarország", "HU"),
])
def test_is_foreign_needs_country_evidence(extra, iso):
    d = R.interpret_receipt(dict(BASE, country_printed=iso), FOREIGN_TEXT + extra, TODAY)
    assert d["fields"]["is_foreign"] is True and d["marks"]["country"] == "check" and d["seen"]["country_printed"] == iso
    assert "foreign_receipt" in [w["code"] for w in d["warnings"]]


@pytest.mark.parametrize("text", [FOREIGN_TEXT + "DATUM 05.03.2026", FOREIGN_TEXT + "Dátum predaja", FOREIGN_TEXT + "AUTOMATICKY",
                                  FOREIGN_TEXT + "Tankstelle Süd", FOREIGN_TEXT, FOREIGN_TEXT + "ATU1"])
def test_country_inferred_from_language_is_dropped(text):
    d = R.interpret_receipt(dict(BASE, country_printed="AT"), text, TODAY)
    assert d["fields"]["is_foreign"] is None and d["seen"]["country_printed"] is None
    assert "country_not_in_text" in [w["code"] for w in d["warnings"]] and d["marks"]["country"] == "check"
    assert d["reasons"]["country"] == R.REASON_TEXTS["country_not_in_text"]


def test_country_sk_never_foreign_and_bad_codes_ignored():
    assert draft(country_printed="SK")["fields"]["is_foreign"] is None
    for bad in ("Austria", "AUT", "A", "", None, "a1"):
        d = draft(country_printed=bad)
        assert d["fields"]["is_foreign"] is None and d["seen"]["country_printed"] is None
        assert d["marks"]["country"] == "ok"


def test_country_in_text_standalone_token_not_substring():
    assert R.country_in_text("AT", "x AT-1010") and R.country_in_text("AT", "(AT)")
    assert not R.country_in_text("AT", "DATUM") and not R.country_in_text("AT", "at 12:00 uhr") and not R.country_in_text("AT", "KAUFMANN")


# ---------------------------------------------------------------- city, seen and caps
def test_city_cleaning():
    assert R.clean_city("A\x00B\x1fC\n  D") == "A B C D"
    assert len(R.clean_city("x" * 500)) == 128
    assert R.clean_city("   ") is None and R.clean_city(None) is None and R.clean_city(5) is None


def test_seen_values_are_cut_and_cleaned():
    d = R.interpret_receipt(dict(BASE, fuel_type="Die\x00sel " + "x" * 200), TEXT, TODAY)
    assert "\x00" not in d["seen"]["fuel_type"] and len(d["seen"]["fuel_type"]) <= 40


# ---------------------------------------------------------------- the model reply
def test_parse_extraction_drops_unknown_keys():
    import json as _j
    r, nf = R.parse_extraction(_j.dumps({"receipts": [dict({k: None for k in R.RECEIPT_KEYS}, date_text="1.1.2026", extra="x")], "non_fuel_count": 2, "more": 1}))
    assert nf == 2 and "extra" not in r[0] and r[0]["total_text"] is None and r[0]["date_text"] == "1.1.2026"


@pytest.mark.parametrize("bad", ['not json', '[]', '{"receipts":{},"non_fuel_count":1}', '{"receipts":[],"non_fuel_count":"1"}',
                                 '{"receipts":[{"date_text":5}],"non_fuel_count":0}', '{"receipts":["x"],"non_fuel_count":0}',
                                 '{"receipts":[],"non_fuel_count":-1}', '{"receipts":[],"non_fuel_count":true}', '{"receipts":[]}',
                                 '{"receipts":[{"quantity_unit":["l"]}],"non_fuel_count":0}', '[' * 100000])
def test_parse_extraction_violations_never_echo(bad):
    with pytest.raises(R.SchemaError) as e:
        R.parse_extraction(bad)
    assert str(e.value) == "schema"


def test_reply_text_string_or_chunks():
    assert R.reply_text([{"type": "thinking", "text": "no"}, {"type": "text", "text": "a"}, {"type": "text", "text": "b"}]) == "ab"
    assert R.reply_text("x") == "x" and R.reply_text(None) == "" and R.reply_text([5, {"type": "text"}]) == ""


def test_long_model_strings_are_cut():
    import json as _j
    r, _ = R.parse_extraction(_j.dumps({"receipts": [dict({k: None for k in R.RECEIPT_KEYS}, city="y" * 5000)], "non_fuel_count": 0}))
    assert len(r[0]["city"]) == R.MAX_TEXT_CHARS


def test_warning_and_reason_tables_cover_every_contract_code():
    for code in ("date_invalid", "date_ambiguous", "date_future", "number_ambiguous", "arithmetic_mismatch", "arithmetic_not_computable",
                 "liters_out_of_band", "unit_kWh", "unit_kg", "unit_other", "currency_missing", "not_in_text", "country_not_in_text",
                 "foreign_receipt"):
        assert R.WARNING_TEXTS[code]


# ================================================================ round 2 (pure logic)
# ---- S1 negative amounts
@pytest.mark.parametrize("text", ["-27,19", "−27,19", "–27,19", "27,19-", "(27,19)", "- 27,19", "-27,19 l", "Menge: -27,19", "27,19 l-"])
def test_signed_shapes_are_negative(text):
    assert R.is_negative(text) is True


@pytest.mark.parametrize("text", ["27,19", "27,19 l", "05-03-2026 27,19", "Diesel-27,19", "27,19 - Diesel", "1,659 EUR/l", None, ""])
def test_unsigned_shapes_are_not_negative(text):
    assert R.is_negative(text) is False


@pytest.mark.parametrize("q,p,t", [("-27,19", "1,659", "45,11"), ("27,19", "-1,659", "45,11"), ("27,19", "1,659", "-45,11"),
                                   ("-27,19", "-1,659", "45,11"), ("-27,19", "1,659", "-45,11"), ("27,19", "-1,659", "-45,11"),
                                   ("-27,19", "-1,659", "-45,11"), ("(27,19)", "1,659", "45,11"), ("27,19", "1,659", "45,11-")])
def test_negative_quantity_price_or_total_never_resolves(q, p, t):
    r = R.resolve_numbers(q, p, t)
    assert (r["status"], r["q"], r["p"], r["t"]) == ("negative", None, None, None)


@pytest.mark.parametrize("q,p,t", [("-27,19 l", "1,659", "45,11"), ("27,19 l", "-1,659", "45,11"), ("27,19 l", "1,659", "-45,11 EUR"),
                                   ("-27,19 l", "-1,659", "-45,11 EUR")])
def test_negative_end_to_end_is_not_prefilled_and_flagged(q, p, t):
    text = f"05.03.2026 {q} {p} {t} EUR"
    d = R.interpret_receipt(dict(BASE, quantity_text=q, unit_price_text=p, total_text=t), text, TODAY)
    assert d["fields"]["liters"] is None and d["fields"]["total_price_eur"] is None
    assert [d["marks"][k] for k in ("liters", "unit_price", "total")] == ["check"] * 3
    assert [w["code"] for w in d["warnings"]] == ["negative_amount"]
    assert d["warnings"][0]["text"] == "Bloček obsahuje zápornú sumu (vrátenie?), skontroluj ho."
    assert d["reasons"]["total"] == R.REASON_TEXTS["negative"]


# ---- S2 country from another receipt
PAGE_TWO_COUNTRIES = "Tankstelle Wien Österreich 05.03.2026 27,19 l 1,659 45,11 EUR\n---\nSlovensko Bratislava 06.03.2026 30,00 l 1,700 51,00 EUR"


def test_mixed_country_page_with_two_receipts_never_prefills_foreign():
    d = R.interpret_receipt(dict(BASE, country_printed="AT"), PAGE_TWO_COUNTRIES, TODAY, page_receipts=2)
    assert d["fields"]["is_foreign"] is None and d["marks"]["country"] == "check"
    assert "country_uncertain" in [w["code"] for w in d["warnings"]] and "foreign_receipt" not in [w["code"] for w in d["warnings"]]
    assert [w["text"] for w in d["warnings"] if w["code"] == "country_uncertain"] == ["Na strane je viac krajín, krajinu nastav ručne."]


def test_same_country_page_with_two_receipts_keeps_foreign():
    text = "Wien Österreich 05.03.2026 27,19 l 1,659 45,11 EUR\n--\nGraz AT 06.03.2026 30,00 l 1,700 51,00 EUR"
    d = R.interpret_receipt(dict(BASE, country_printed="AT"), text, TODAY, page_receipts=2)
    assert d["fields"]["is_foreign"] is True and "country_uncertain" not in [w["code"] for w in d["warnings"]]


def test_a_mixed_country_page_is_uncertain_even_when_the_model_reports_one_receipt():
    # T6 (round 3): keyed on the page evidence, not on the model's receipt count (it may have merged two receipts)
    d = R.interpret_receipt(dict(BASE, country_printed="AT"), PAGE_TWO_COUNTRIES, TODAY, page_receipts=1)
    assert d["fields"]["is_foreign"] is None and d["marks"]["country"] == "check"
    assert "country_uncertain" in [w["code"] for w in d["warnings"]]


def test_single_country_page_with_one_receipt_is_unchanged():
    d = R.interpret_receipt(dict(BASE, country_printed="AT"), "Wien Österreich 05.03.2026 27,19 l 1,659 45,11 EUR", TODAY, page_receipts=1)
    assert d["fields"]["is_foreign"] is True and "country_uncertain" not in [w["code"] for w in d["warnings"]]


# ---- S3 evidence boundaries
@pytest.mark.parametrize("printed,text", [("3.12.2026", "Datum 13.12.2026"), ("03.12.20", "03.12.2026 10:11"), ("1,68", "Cena 1,683 EUR"),
                                          ("27,19", "Menge 127,19 l"), ("45,11", "Summe 45,119"), ("12.2026", "3.12.2026 x")])
def test_evidence_is_boundary_aware(printed, text):
    assert not R.evidence(printed, text, "date" if printed.count(".") >= 1 and printed[0].isdigit() and len(printed) > 6 else None)


@pytest.mark.parametrize("printed,text,kind", [("3.12.2026", "x\nDatum: 3.12.2026 14:32", "date"), ("1,683", "Cena 1,683 EUR/l", None),
                                               ("27,19 l", "Menge: 27,19 l Preis", None), ("45,11", "Summe 45,11", None), ("3.12.2026", "3.12.2026", "date")])
def test_evidence_still_matches_inside_a_longer_line(printed, text, kind):
    assert R.evidence(printed, text, kind)


def test_date_prefixed_by_digit_and_separator_is_refused():
    assert not R.evidence("3.12.2026", "1.3.12.2026", "date") and not R.evidence("3.12.2026", "1-3.12.2026", "date")


def test_boundary_through_the_draft_for_every_field():
    text = "Datum 13.12.2026 Menge 127,19 l Cena 11,659 Summe 145,11"
    d = R.interpret_receipt(dict(BASE, date_text="3.12.2026", quantity_text="27,19", unit_price_text="1,659", total_text="45,11"), text, TODAY)
    assert d["fields"]["refuel_date"] is None and d["fields"]["liters"] is None and d["fields"]["total_price_eur"] is None
    assert [w["code"] for w in d["warnings"]].count("not_in_text") == 1
    assert all(d["seen"][k] is None for k in ("date_text", "quantity_text", "unit_price_text", "total_text"))


# ---- S4 extraction keys
def _item(**kw):
    base = {k: None for k in R.RECEIPT_KEYS}
    base.update(kw)
    return base


def test_every_receipt_key_must_be_present():
    import json as _j
    for key in R.RECEIPT_KEYS:
        item = _item()
        del item[key]
        if key in R.OPTIONAL_KEYS:                       # round 6: a reply without the two new keys reads them as null
            ok, _ = R.parse_extraction(_j.dumps({"receipts": [item], "non_fuel_count": 0}))
            assert ok[0][key] is None
            continue
        with pytest.raises(R.SchemaError):
            R.parse_extraction(_j.dumps({"receipts": [item], "non_fuel_count": 0}))
    ok, _ = R.parse_extraction(_j.dumps({"receipts": [_item(extra="x")], "non_fuel_count": 0}))
    assert "extra" not in ok[0] and set(ok[0]) == set(R.RECEIPT_KEYS)


@pytest.mark.parametrize("unit", ["l", "kg", "kWh", "other", None])
def test_allowed_units(unit):
    import json as _j
    assert R.parse_extraction(_j.dumps({"receipts": [_item(quantity_unit=unit)], "non_fuel_count": 0}))[0][0]["quantity_unit"] == unit


@pytest.mark.parametrize("unit", ["L", "litres", "gallon", "", "KWH", "m3"])
def test_other_units_are_a_schema_failure(unit):
    import json as _j
    with pytest.raises(R.SchemaError):
        R.parse_extraction(_j.dumps({"receipts": [_item(quantity_unit=unit)], "non_fuel_count": 0}))


# ---- S9 currency evidence
@pytest.mark.parametrize("cur,text", [("EUR", "x 45,11 EUR"), ("€", "45,11 €"), ("Eur", "45,11 Eur"), ("euro", "45,11 Euro"), ("EUR", "45,11 eur")])
def test_currency_printed_in_the_text_counts(cur, text):
    d = R.interpret_receipt(dict(BASE, currency=cur), "05.03.2026 27,19 l 1,659 " + text, TODAY)
    assert d["seen"]["currency"] == "EUR" and d["marks"]["total"] == "ok" and d["warnings"] == []


def test_currency_not_in_the_text_is_none_and_money_is_checked():
    d = R.interpret_receipt(dict(BASE, currency="EUR"), "05.03.2026 27,19 l 1,659 45,11", TODAY)
    assert d["seen"]["currency"] is None and d["marks"]["total"] == "check" and d["marks"]["unit_price"] == "check"
    assert [w["code"] for w in d["warnings"]] == ["currency_missing"]
    d = R.interpret_receipt(dict(BASE, currency="EUR"), "05.03.2026 27,19 l 1,659 45,11 EURO", TODAY)
    assert d["seen"]["currency"] == "EUR"
    assert not R.interpret_receipt(dict(BASE, currency="EUR"), "05.03.2026 27,19 l 1,659 45,11 EUROPA", TODAY)["seen"]["currency"]


# ---- S10 text cut
def test_page_text_cut_warning_on_the_draft():
    d = R.interpret_receipt(BASE, TEXT, TODAY, text_cut=True)
    assert [w["code"] for w in d["warnings"]] == ["page_text_cut"]
    assert d["warnings"][0]["text"] == "Text strany bol príliš dlhý, časť sa nečítala."
    assert R.interpret_receipt(BASE, TEXT, TODAY)["warnings"] == []


# ---- T4 (round 3, replaces the S12 tests: the time-like heuristic was removed, it silently picked a date)
@pytest.mark.parametrize("text", ["03.12.2026 a 15.12.26", "Datum 03.12.2026 / Fällig 15.12.26", "01.02.2026 03.02.26", "03.12.2026 10.12.15"])
def test_a_second_valid_date_makes_the_string_ambiguous(text):
    assert R.parse_date(text) == (None, "ambiguous")


@pytest.mark.parametrize("text", ["03.12.2026 10:12:15", "03.12.2026 10.45.12", "03.12.2026 14.61.15"])
def test_a_time_or_an_invalid_short_match_stays_a_single_date(text):
    assert R.parse_date(text) == (date(2026, 12, 3), "ok")


def test_two_four_digit_dates_and_two_digit_pairs_stay_ambiguous():
    assert R.parse_date("03.12.2026 a 04.12.2026") == (None, "ambiguous")
    assert R.parse_date("03.12.26 a 04.12.26") == (None, "ambiguous")


# ---- S13
def test_no_double_warning_on_a_kwh_receipt():
    d = R.interpret_receipt(dict(BASE, quantity_unit="kWh", quantity_text="350,00", unit_price_text="1,500", total_text="525,00"),
                            "05.03.2026 350,00 1,500 525,00 EUR", TODAY)
    assert [w["code"] for w in d["warnings"]] == ["unit_kWh"]


def test_number_token_does_not_span_a_newline():
    assert R.number_candidates("27,19\n1,659") == [27.19]
    assert R.number_candidates("1 234,56") == [1234.56]


# ================================================================ round 3
# ---- T1 sign from the OCR text
@pytest.mark.parametrize("printed,page,expected", [
    ("27,19", "Storno -27,19 l", True), ("27,19", "Storno −27,19 l", True), ("27,19", "Storno –27,19 l", True),
    ("45,11", "Summe -€45,11", True), ("45,11", "Summe €-45,11", True), ("45,11", "Summe -EUR 45,11", True), ("45,11", "Summe EUR-45,11", True),
    ("45,11", "Summe: 45,11-", True), ("45,11", "Summe 45,11-EUR", True), ("45,11", "Summe: (45,11)", True),
    ("45,11", "Summe: (45,11 EUR)", True), ("45,11", "(45,11)", True), ("45,11", "Betrag:\n(45,11)", True),
    ("27,19", "27,19 l\nStorno\n-27,19 l", True),                         # ANY occurrence counts
    ("27,19", "Menge 27,19 l", False), ("41,23", "- 41,23 l", False), ("1,683", "Cena - 1,683", False),
    ("1,683", "41,23 l (1,683 EUR/l)", False), ("41,23", "41,23 l (1,683 EUR/l)", False), ("27,19", "Diesel-27,19", False),
    ("27,19", "27,19-30,00", False), ("27,19", "05.03.2026-27,19", False), ("45,11", "Summe 45,11 EUR", False),
    ("45,11", "Betrag: (Summe 45,11)", False), ("45,11", "Summe (45,11)", False),   # a label without a colon is not enough
     ("45,11", "Summe 45,11 (inkl. MwSt)", False),
])
def test_sign_is_read_from_the_ocr_context(printed, page, expected):
    assert R.ocr_negative(printed, page) is expected


CODEX_PAGE = "05.03.2026 Storno -27,19 l -1,659 -45,11 EUR"


def test_the_model_dropping_the_sign_does_not_make_a_refund_a_purchase():
    d = R.interpret_receipt(dict(BASE, quantity_text="27,19", unit_price_text="1,659", total_text="45,11"), CODEX_PAGE, TODAY)
    assert d["fields"]["liters"] is None and d["fields"]["total_price_eur"] is None
    assert [d["marks"][k] for k in ("liters", "unit_price", "total")] == ["check"] * 3
    assert [w["code"] for w in d["warnings"]] == ["negative_amount"]


@pytest.mark.parametrize("total_layout", ["-€45,11", "€-45,11", "-EUR 45,11", "EUR-45,11", "45,11-", "45,11-EUR", "(45,11)", "(45,11 EUR)"])
def test_every_sign_layout_in_the_text_blocks_the_prefill(total_layout):
    page = f"05.03.2026 27,19 l 1,659 EUR/l Summe: {total_layout} EUR"
    d = R.interpret_receipt(dict(BASE), page, TODAY)
    assert d["fields"]["total_price_eur"] is None and d["marks"]["total"] == "check"
    assert "negative_amount" in [w["code"] for w in d["warnings"]]


@pytest.mark.parametrize("line", ["- 27,19 l 1,659 45,11 EUR", "Diesel-27,19 l 1,659 45,11 EUR", "27,19 l (1,659 EUR/l) 45,11 EUR"])
def test_false_positives_stay_positive(line):
    d = R.interpret_receipt(dict(BASE), "05.03.2026 " + line, TODAY)
    assert d["fields"]["liters"] == 27.19 and d["marks"]["liters"] == "ok" and d["warnings"] == []


# ---- T2 country uncertainty also for SK
MIXED = "Wien Österreich 05.03.2026 27,19 l 1,659 45,11 EUR\n---\nSlovensko Bratislava 06.03.2026 30,00 l 1,700 51,00 EUR"


@pytest.mark.parametrize("country", ["SK", "AT", None, "DE"])
def test_uncertain_page_marks_every_draft_whatever_the_model_country(country):
    d = R.interpret_receipt(dict(BASE, country_printed=country), MIXED, TODAY, page_receipts=2)
    assert d["fields"]["is_foreign"] is None and d["marks"]["country"] == "check"
    assert "country_uncertain" in [w["code"] for w in d["warnings"]]


def test_one_country_page_or_one_receipt_is_not_uncertain():
    d = R.interpret_receipt(dict(BASE, country_printed="SK"), "Slovensko 05.03.2026 27,19 l 1,659 45,11 EUR", TODAY, page_receipts=2)
    assert d["marks"]["country"] == "ok" and d["warnings"] == []
    d = R.interpret_receipt(dict(BASE, country_printed="SK"), MIXED, TODAY, page_receipts=1)
    assert d["marks"]["country"] == "check"        # T6: one reported receipt does not make a mixed page certain
