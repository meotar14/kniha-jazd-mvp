"""Round 4, H: the false-flag corpus. SYNTHETIC receipts only (real OCR text of invented receipts, hand-made honest pages).

The model object is BUILT FROM THE TRUTH (the printed strings are looked for on the page, as a model that reads would
return them); the expectation is DERIVED from the truth by fixed rules, independent of the code under test. This module
imports nothing from `app`, so the same file measures an older version (see `run_corpus.py`)."""
import json
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))


def _flat(text):
    return re.sub(r"[\s    ]+", " ", unicodedata.normalize("NFKC", text))


def _num_candidates(value, decimals):
    out = []
    for d in dict.fromkeys((decimals, 2, 3)):
        s = f"{value:.{d}f}"
        out += [s.replace(".", ","), s]
        if value >= 1000:
            whole, frac = s.split(".")
            grouped = f"{int(whole):,}"
            out += [grouped.replace(",", ".") + "," + frac, grouped + "." + frac, grouped.replace(",", " ") + "," + frac]
    return list(dict.fromkeys(out))


def _on_page(candidate, flat):
    return re.search(r"(?<![\d.,])" + re.escape(candidate) + r"(?!\d)(?![.,]\d)", flat) is not None


def printed_number(value, flat, decimals=2):
    """The printed string of `value` as it stands on the page (comma first); the default comma form when it is not there."""
    for candidate in _num_candidates(value, decimals):
        if _on_page(candidate, flat):
            return candidate
    return f"{value:.{decimals}f}".replace(".", ",")


def printed_date(iso, flat):
    y, m, d = iso.split("-")
    options = [f"{d}.{m}.{y}", f"{int(d)}.{int(m)}.{y}", f"{d}.{m}.{y[2:]}", f"{int(d)}.{int(m)}.{y[2:]}", f"{d}/{m}/{y}", f"{d}/{m}/{y[2:]}", iso]
    for option in options:
        if re.search(r"(?<![\d.\-/])" + re.escape(option) + r"(?!\d)", flat):
            return option
    return options[0]


def missing_values(text, receipts):
    flat = _flat(text)
    lacks = []
    for t in receipts:
        for name, value in (("liters", t["quantity"]), ("total", t["total"])):
            if not any(_on_page(c, flat) for c in _num_candidates(value, 2)):
                lacks.append(name)
        y, m, d = t["date"].split("-")
        if not any(re.search(r"(?<![\d.\-/])" + re.escape(o) + r"(?!\d)", flat)
                   for o in (f"{d}.{m}.{y}", f"{int(d)}.{int(m)}.{y}", f"{d}.{m}.{y[2:]}", f"{int(d)}.{int(m)}.{y[2:]}", f"{d}/{m}/{y}", f"{d}/{m}/{y[2:]}", t["date"])):
            lacks.append("date")
    return lacks


COUNTRY_MARKERS = {"SK": ("SLOVENSKO", "IČ DPH SK"), "CZ": ("ČESKO", "DIČ CZ"), "AT": ("ÖSTERREICH", "UID ATU"),
                   "DE": ("DEUTSCHLAND", "USt-IdNr. DE"), "IT": ("ITALIA", "P.IVA IT")}


def printed_country(locale, text):
    """The country a model that reads would name: only when the page prints it (a name or the VAT prefix)."""
    return locale if any(marker.lower() in text.lower() for marker in COUNTRY_MARKERS[locale]) else None


def model_object(t, text):
    """What a model that READS would return for this truth receipt."""
    flat = _flat(text)
    price_decimals = 3 if t["currency"] == "EUR" else 2
    return {"date_text": printed_date(t["date"], flat), "quantity_text": printed_number(t["quantity"], flat), "quantity_unit": t["unit"],
            "unit_price_text": printed_number(t["quantity_price"], flat, price_decimals), "total_text": printed_number(t["total"], flat),
            "discount_text": None, "paid_text": None, "currency": t["currency"], "country_printed": printed_country(t["locale"], text), "city": None, "fuel_type": t["fuel_type"]}


def expectation(t, receipts):
    """What an HONEST draft of this truth receipt may legitimately show. Anything beyond is a false flag."""
    countries = {r["locale"] for r in receipts}
    currencies = {r["currency"] for r in receipts}
    foreign_currency = t["currency"] != "EUR"
    foreign_country = t["locale"] != "SK"
    non_litre = t["unit"] != "l"
    mixed_country = len(countries) > 1
    mixed_currency = len(currencies) > 1
    amber_ok = {"date": False, "liters": False, "unit_price": foreign_currency or (mixed_currency and not foreign_currency),
                "total": foreign_currency or (mixed_currency and not foreign_currency), "country": foreign_country or mixed_country}
    codes = set()
    if non_litre:
        codes.add("unit_" + t["unit"])
    if foreign_currency:
        codes.add("currency_" + t["currency"])
    if foreign_country:
        codes.add("foreign_receipt")
    if mixed_country:
        codes.add("country_uncertain")
    if mixed_currency and not foreign_currency:
        codes.add("currency_conflict")
    return {"mixed": mixed_country or mixed_currency, "amber_ok": amber_ok, "codes": codes, "money_expected": not foreign_currency, "litres_expected": not non_litre}


def load():
    return json.load(open(os.path.join(HERE, "data_r4_corpus.json"), encoding="utf-8"))["pages"]


def judge(interpret, today, pages=None):
    """Runs every draft of every page through `interpret(raw, text, today, page_receipts)` and counts.
    -> dict(drafts, wrong_amber, silent_wrong, details=[(page, index, why)])"""
    pages = pages or load()
    result = {"drafts": 0, "wrong_amber": 0, "wrong_amber_single": 0, "silent_wrong": 0, "wrong_value": 0, "details": []}
    for pid, page in sorted(pages.items()):
        if page["ocr_lacks"]:
            continue                                      # the OCR does not contain the value: amber is the RIGHT answer, not counted
        for index, t in enumerate(page["receipts"], start=1):
            raw = model_object(t, page["text"])
            draft = interpret(raw, page["text"], today, len(page["receipts"]))
            exp = expectation(t, page["receipts"])
            result["drafts"] += 1
            why = []
            marks, fields = draft["marks"], draft["fields"]
            wrong = []
            if fields["refuel_date"] not in (None, t["date"]):
                wrong.append("date")
                result["silent_wrong"] += marks["date"] == "ok"
            if fields["liters"] is not None and (not exp["litres_expected"] or abs(fields["liters"] - t["litres"]) > 0.01):
                wrong.append("liters")
                result["silent_wrong"] += marks["liters"] == "ok"
            if fields["total_price_eur"] is not None and exp["money_expected"] and abs(fields["total_price_eur"] - t["total"]) > 0.02:
                wrong.append("total")
                result["silent_wrong"] += marks["total"] == "ok"
            if exp["money_expected"] and fields["total_price_eur"] is None:
                wrong.append("total empty")
            if exp["litres_expected"] and fields["liters"] is None:
                wrong.append("liters empty")
            if fields["refuel_date"] is None:
                wrong.append("date empty")
            result["wrong_value"] += bool(wrong)
            for name in ("date", "liters", "unit_price", "total", "country"):
                if marks[name] == "check" and not exp["amber_ok"][name]:
                    why.append(f"{name}=check")
            if exp["money_expected"]:
                for name in (("total",) if not exp["litres_expected"] else ("unit_price", "total")):
                    if marks[name] == "missing":
                        why.append(f"{name}=missing")
            if exp["litres_expected"] and marks["liters"] == "missing":
                why.append("liters=missing")
            extra = {w["code"] for w in draft["warnings"]} - exp["codes"]
            if extra:
                why.append("warnings " + ",".join(sorted(extra)))
            if why:
                result["wrong_amber"] += 1
                result["wrong_amber_single"] += not exp["mixed"]
                result["details"].append((pid, index, "; ".join(why)))
    return result


# ---------------------------------------------------------------- round 4c (V13): honest shapes the generator never prints
HONEST_RAW = {"date_text": "03.12.2026", "quantity_text": "41,23", "quantity_unit": "l", "unit_price_text": "1,683", "total_text": "69,39",
              "currency": "EUR", "country_printed": "SK", "city": None, "fuel_type": "Diesel"}
_SK = "IČ DPH SK2020123456\nSlovensko"
HONEST_V13 = [
    ("cash payment with a change line above the date", "Diesel 41,23 l x 1,683 69,39 EUR\nHotovosť 100,00\nZmena 31,61 EUR\n03.12.2026 14:32\n" + _SK, {}),
    ("table row with an empty dash cell", "Dátum: 03.12.2026\n| Diesel | 41,23 l | 1,683 | 69,39 EUR | - |\n" + _SK, {}),
    ("loyalty points line", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nBody 41\nZostatok 1 234\n" + _SK, {}),
    ("uppercase receipt", "USCHOVAJTE BLOČEK\nĎAKUJEME ZA NÁKUP\nDIESEL 41,23 L X 1,683 69,39 EUR\nDÁTUM: 03.12.2026\nIČ DPH SK2020123456 SLOVENSKO", {}),
    ("tab separated with the unit printed", "Dátum: 03.12.2026\nDiesel\t41,23 l\t1,683\t69,39\tEUR\n" + _SK, {}),
    ("one value per line", "Dátum: 03.12.2026\nMnožstvo:\n41,23 l\nCena za liter:\n1,683 EUR\nSpolu:\n69,39 EUR\n" + _SK, {}),
    ("returned zero line", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nVrátené 0,00\n" + _SK, {}),
    ("discount on the basket", "Dátum: 03.12.2026\nDiesel 41,23 l x 1,683 69,39 EUR\nZľava 0,00\n" + _SK, {}),      # round 6: a NEGATIVE amount after the fuel line is amber by design (test_r6)
    ("date after a long footer", "Diesel 41,23 l x 1,683 69,39 EUR\n" + _SK + "\nĎakujeme za nákup\nTel. 02/123 456\nwww.example.test\nPrajeme šťastnú cestu\nKarta *** 0000\n03.12.2026", {}),
    ("date with a time on its own line", "Diesel 41,23 l x 1,683 69,39 EUR\n03.12.2026 14:32\n" + _SK, {}),
]


def honest_v13_counts(interpret, today):
    """(failed, names): a page FAILS when any mark is not `ok` or a warning is present."""
    failed = []
    for name, page, kw in HONEST_V13:
        d = interpret(dict(HONEST_RAW, **kw), page, today, 1)
        if d["warnings"] or set(d["marks"].values()) != {"ok"}:
            failed.append(name)
    return len(failed), failed
