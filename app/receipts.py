"""Reading fuel receipts (0.9.0): THE MODEL READS, OUR CODE INTERPRETS.

Part 1 (this block) is pure: dates, numbers, the arithmetic resolver, the evidence check, the country rule, the draft
built from one model receipt, the strict parser of the model reply and the FIXED Slovak texts. No I/O, no network.
Part 2 (below) is the admission class, the HTTP client and the two upstream calls, part 3 the route logic.

Rules that never bend: a printed string the model returns must occur in the OCR text of THAT page, else it is dropped;
numbers are resolved by arithmetic, never by a silent pick; only litres fill litres and only EUR fills money; model text
never reaches a code, a warning, a reason or a log line (every text a user sees comes from the tables below).
"""
import itertools
import re
import unicodedata
from datetime import date, timedelta

from .fuel import PRICE_PER_LITRE_MAX as PRICE_MAX, PRICE_PER_LITRE_MIN as PRICE_MIN

LITRES_MAX = 300.0
FUEL_TEXT_FIELDS = ("date_text", "quantity_text", "unit_price_text", "total_text")
MAX_TEXT_CHARS = 200          # a model string longer than this is cut (the evidence check works on the cut value)
SEEN_MAX_CHARS = 64
MAX_RECEIPTS_PER_UPLOAD = 40
MAX_PAGE_TEXT_CHARS = 20000
FUTURE_DAYS = 2

# ---------------------------------------------------------------- fixed Slovak texts (never model text)
WARNING_TEXTS = {
    "date_invalid": "Dátum na bločku sa nepodarilo prečítať.",
    "date_ambiguous": "Na bločku je viac rôznych dátumov, vyber správny.",
    "date_future": "Dátum je v budúcnosti, skontroluj ho.",
    "number_ambiguous": "Čísla na bločku sa dajú prečítať viacerými spôsobmi, doplň ich ručne.",
    "arithmetic_mismatch": "Litre × cena za liter sa nerovnajú sume, skontroluj bloček.",
    "arithmetic_not_computable": "Chýba litre, cena za liter alebo suma, výpočet sa nedal skontrolovať.",
    "liters_out_of_band": "Počet litrov vyzerá nepravdepodobne, skontroluj ho.",
    "unit_kWh": "Bloček je za elektrinu (kWh), litre sa nevyplnili.",
    "unit_kg": "Bloček je v kilogramoch, litre sa nevyplnili.",
    "unit_other": "Jednotka na bločku nie je liter, litre sa nevyplnili.",
    "currency_missing": "Menu na bločku sa nepodarilo rozpoznať, skontroluj sumu.",
    "not_in_text": "Hodnota sa v texte bločku nenašla, vynechala sa.",
    "country_not_in_text": "Krajina sa v texte bločku nenašla, zahraničie sa neoznačilo.",
    "foreign_receipt": "Na bločku je iná krajina než Slovensko, skontroluj označenie zahraničia.",
}
CURRENCY_WARNING = "Bloček je v mene {code}, suma sa nevyplnila."

REASON_TEXTS = {
    "date_missing": "Dátum sa na bločku nenašiel.",
    "date_invalid": "Dátum sa nepodarilo prečítať.",
    "date_ambiguous": "Na bločku je viac rôznych dátumov.",
    "date_future": "Dátum je v budúcnosti.",
    "date_not_in_text": "Dátum sa v texte bločku nenašiel.",
    "missing": "Hodnota sa na bločku nenašla.",
    "not_in_text": "Hodnota sa v texte bločku nenašla.",
    "arith": "Litre × cena sa nerovnajú sume.",
    "ambiguous": "Číslo sa dá prečítať viacerými spôsobmi.",
    "unreadable": "Číslo sa nepodarilo prečítať.",
    "not_computable": "Výpočet litre × cena sa nedal skontrolovať.",
    "out_of_band": "Počet litrov je mimo rozumného rozsahu.",
    "unit": "Bloček nie je v litroch.",
    "currency": "Bloček nie je v eurách.",
    "currency_missing": "Na bločku nie je vidieť menu.",
    "foreign": "Bloček je zo zahraničia.",
    "country_not_in_text": "Krajina sa v texte bločku nenašla.",
}

# ---------------------------------------------------------------- whitespace / evidence
_WS = re.compile(r"[\s    ]+")
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def norm_ws(text) -> str:
    return _WS.sub(" ", text or "").strip()


def evidence(printed, ocr_text) -> bool:
    """True when the printed string occurs in the OCR text (after whitespace normalisation)."""
    if not isinstance(printed, str) or not printed.strip() or not isinstance(ocr_text, str):
        return False
    return norm_ws(printed) in norm_ws(ocr_text)


def clean_text(value, limit: int):
    """A model string for display: control characters and runs of whitespace become one space, cut at `limit`."""
    if not isinstance(value, str):
        return None
    value = norm_ws(_CTRL.sub(" ", value))[:limit].strip()
    return value or None


def clean_city(value):
    return clean_text(value, 128)


# ---------------------------------------------------------------- dates (day first, never month first)
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_DMY = re.compile(r"(?<![\d.])(\d{1,2})\s?([./])\s?(\d{1,2})\s?\2\s?(\d{4}|\d{2})(?!\d)")


def parse_date(text):
    """(date | None, status). status: 'ok' | 'none' (nothing date-like) | 'invalid' | 'ambiguous' (two different dates).
    Day first for every non-ISO shape, never swapped; a two-digit year is 20YY."""
    if not isinstance(text, str) or not text.strip():
        return None, "none"
    found, bad, spans = [], False, []
    for m in _ISO.finditer(text):
        spans.append(m.span())
        try:
            found.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            bad = True
    for m in _DMY.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        day, month, year = int(m.group(1)), int(m.group(3)), m.group(4)
        year = 2000 + int(year) if len(year) == 2 else int(year)
        try:
            found.append(date(year, month, day))
        except ValueError:
            bad = True
    found = [d for d in found if 2000 <= d.year <= 2099]
    unique = sorted(set(found))
    if len(unique) == 1:
        return unique[0], "ok"
    if len(unique) > 1:
        return None, "ambiguous"
    return None, "invalid" if bad or _ISO.search(text) or _DMY.search(text) else "none"


# ---------------------------------------------------------------- numbers
_NUMTOK = re.compile(r"\d[\d.,\s    '’]*\d|\d")
_NUM_SEPARATORS = re.compile(r"[\s    '’]")


def number_candidates(text) -> list[float]:
    """All plausible readings of the number inside `text` ('1.659' -> 1.659 and 1659.0)."""
    if not isinstance(text, str):
        return []
    m = _NUMTOK.search(text)
    if not m:
        return []
    token = _NUM_SEPARATORS.sub("", m.group(0))
    out: list[float] = []

    def add(value: str) -> None:
        try:
            number = float(value)
        except ValueError:
            return
        if number not in out:
            out.append(number)

    has_comma, has_point = "," in token, "." in token
    if has_comma and has_point:
        decimal = "," if token.rfind(",") > token.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        head, _, tail = token.rpartition(decimal)
        if thousands in tail or not tail:
            return []
        add(head.replace(thousands, "") + "." + tail)
    elif has_comma or has_point:
        sep = "," if has_comma else "."
        parts = token.split(sep)
        if len(parts) > 2:                                  # 1.234.567 -> thousands only
            if all(len(p) == 3 for p in parts[1:]) and 1 <= len(parts[0]) <= 3:
                add("".join(parts))
        else:
            head, tail = parts
            if head == "":
                add("0." + tail)
            else:
                add(head + "." + tail)                      # decimal reading first
                if len(tail) == 3 and 1 <= len(head) <= 3:
                    add(head + tail)                        # thousands reading
    else:
        add(token)
    return out


def _tolerance(total: float) -> float:
    return max(0.05, 0.003 * total)


def resolve_numbers(q_text, p_text, t_text, bands: bool = True) -> dict:
    """Quantity x unit price = total within max(0.05, 0.3 %), inside the bands (unit price PRICE_MIN..PRICE_MAX per litre,
    litres 0..LITRES_MAX; bands=False for a non-EUR currency or kWh/kg: only positivity is required).
    status: 'fit' (exactly one combination), 'ambiguous' (several distinct fits: values None, never a silent pick),
    'nofit' (computable, nothing fits: the plain readings are kept to be marked 'check'), 'incomplete' (a string is
    missing or unreadable: the arithmetic cannot be computed)."""
    qs, ps, ts = number_candidates(q_text), number_candidates(p_text), number_candidates(t_text)

    def plain(c):
        return c[0] if len(c) == 1 else None

    if not (qs and ps and ts):
        return {"q": plain(qs), "p": plain(ps), "t": plain(ts), "status": "incomplete", "fits": 0}
    fits = []
    for q, p, t in itertools.product(qs, ps, ts):
        in_band = (0 < q <= LITRES_MAX and PRICE_MIN <= p <= PRICE_MAX) if bands else (q > 0 and p > 0)
        if in_band and t > 0 and abs(q * p - t) <= _tolerance(t) + 1e-9:
            fits.append((q, p, t))
    if len(fits) == 1:
        q, p, t = fits[0]
        return {"q": q, "p": p, "t": t, "status": "fit", "fits": 1}
    if len(fits) > 1:
        return {"q": None, "p": None, "t": None, "status": "ambiguous", "fits": len(fits)}
    return {"q": qs[0], "p": ps[0], "t": ts[0], "status": "nofit", "fits": 0}


# ---------------------------------------------------------------- unit / currency / country
def norm_unit(unit):
    u = (unit or "").strip().lower().replace(" ", "") if isinstance(unit, str) else ""
    if u in ("l", "lt", "ltr", "liter", "litre", "litr", "litri", "litres", "liters"):
        return "l"
    if u == "kwh":
        return "kWh"
    if u == "kg":
        return "kg"
    return "other" if u else None


_CURRENCY_ALIASES = {"EUR": "EUR", "€": "EUR", "EURO": "EUR", "EUROS": "EUR", "CZK": "CZK", "KČ": "CZK", "KC": "CZK",
                     "HUF": "HUF", "FT": "HUF", "PLN": "PLN", "ZŁ": "PLN", "ZL": "PLN", "CHF": "CHF", "RON": "RON",
                     "LEI": "RON", "HRK": "HRK", "GBP": "GBP", "£": "GBP", "USD": "USD", "$": "USD"}
_CODE = re.compile(r"[A-Z]{3}")


def norm_currency(currency):
    """('EUR' | 'CZK' | any other 3-letter code | None, recognised). A string that is neither a known alias nor three
    capital letters is NOT recognised (its text is never used in a code or a warning)."""
    if not isinstance(currency, str) or not currency.strip():
        return None, True
    c = currency.strip().upper().replace(" ", "")
    if c in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[c], True
    if _CODE.fullmatch(c):
        return c, True
    return None, False


def norm_country(country):
    c = country.strip().upper() if isinstance(country, str) else ""
    return c if re.fullmatch(r"[A-Z]{2}", c) else None


def _fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)).lower()


_COUNTRY_NAMES = {
    "AT": ("austria", "osterreich", "oesterreich", "rakusko", "rakousko", "ostereich"),
    "DE": ("germany", "deutschland", "nemecko", "germania", "allemagne", "alemania"),
    "CZ": ("czech", "czechia", "cesko", "ceska republika", "ceske republiky", "tschechien", "cechia", "repubblica ceca"),
    "IT": ("italy", "italia", "italien", "taliansko", "italie", "italska republika"),
    "HU": ("hungary", "magyarorszag", "madarsko", "ungarn", "ungheria", "hongrie"),
    "PL": ("poland", "polska", "polsko", "polen", "polonia", "pologne"),
    "HR": ("croatia", "hrvatska", "chorvatsko", "kroatien", "croazia", "croatie"),
    "SI": ("slovenia", "slovenija", "slovinsko", "slowenien", "slovenie"),
    "CH": ("switzerland", "schweiz", "svajciarsko", "svycarsko", "svizzera", "suisse", "svizzera"),
    "FR": ("france", "francuzsko", "francie", "frankreich", "francia"),
    "ES": ("spain", "espana", "spanielsko", "spanelsko", "spanien", "spagna"),
    "RO": ("romania", "rumunsko", "rumunsko", "rumanien"),
    "BG": ("bulgaria", "bulharsko", "bulgarien", "bulgarie", "balgariya"),
    "RS": ("serbia", "srbija", "srbsko", "serbien", "serbie"),
    "UA": ("ukraine", "ukrajina", "ukraina", "ukrainische"),
    "NL": ("netherlands", "nederland", "holandsko", "nizozemi", "niederlande", "olanda"),
    "BE": ("belgium", "belgie", "belgicko", "belgien", "belgio", "belgique"),
    "GB": ("united kingdom", "great britain", "velka britania", "velka britanie", "grossbritannien", "regno unito"),
}


def country_in_text(iso: str, ocr_text) -> bool:
    """The country name (several languages), the ISO code as a STANDALONE capital token ('AT-1010', not 'DATUM'), or a
    VAT-style prefix ('ATU12345678', 'CZ 12345678') really occurs in the OCR text."""
    if not isinstance(ocr_text, str) or not re.fullmatch(r"[A-Z]{2}", iso or ""):
        return False
    if re.search(rf"(?<![A-Za-z0-9]){iso}(?![A-Za-z0-9])", ocr_text):
        return True
    if re.search(rf"(?<![A-Za-z0-9]){iso}[ -]?[A-Z]?\d{{7,12}}(?!\d)", ocr_text):
        return True
    folded = _fold(ocr_text)
    return any(re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", folded) for name in _COUNTRY_NAMES.get(iso, ()))


# ---------------------------------------------------------------- the model reply (strict)
RECEIPT_KEYS = ("date_text", "quantity_text", "quantity_unit", "unit_price_text", "total_text", "currency",
                "country_printed", "city", "fuel_type")
MAX_NON_FUEL = 1000


class SchemaError(ValueError):
    """The reply does not match the schema. The message is fixed: the offending value may be receipt content."""

    def __init__(self) -> None:
        super().__init__("schema")


def reply_text(content) -> str:
    """Chat content may be a string or a list of chunks (a `thinking` chunk plus the text chunk): take the text chunks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(c["text"] for c in content if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str))
    return ""


def parse_extraction(text: str) -> tuple[list[dict], int]:
    """(receipts, non_fuel_count) or SchemaError. Unknown keys are dropped, a wrong type anywhere is a violation."""
    import json
    try:
        obj = json.loads(text)
    except (ValueError, TypeError, RecursionError):
        raise SchemaError() from None
    if not isinstance(obj, dict) or not isinstance(obj.get("receipts"), list):
        raise SchemaError()
    non_fuel = obj.get("non_fuel_count")
    if isinstance(non_fuel, bool) or not isinstance(non_fuel, int) or non_fuel < 0:
        raise SchemaError()
    receipts = []
    for item in obj["receipts"]:
        if not isinstance(item, dict):
            raise SchemaError()
        clean = {}
        for key in RECEIPT_KEYS:
            value = item.get(key)
            if value is not None and not isinstance(value, str):
                raise SchemaError()
            clean[key] = value[:MAX_TEXT_CHARS] if isinstance(value, str) else None
        receipts.append(clean)
    return receipts, min(non_fuel, MAX_NON_FUEL)


# ---------------------------------------------------------------- the draft
def _round(value, digits):
    return None if value is None else round(value, digits)


def interpret_receipt(raw: dict, ocr_text: str, today: date | None = None) -> dict:
    """One model receipt -> {fields, seen, marks, reasons, warnings} (the wire format of the contract, without page,
    index and possible_duplicate). `ocr_text` is the text of THAT page."""
    today = today or date.today()
    codes: list[str] = []                     # warning codes in order, deduplicated at the end
    marks: dict[str, str] = {}
    cause: dict[str, str] = {}
    dropped: set[str] = set()

    def text_of(key):
        value = raw.get(key)
        return value if isinstance(value, str) and value.strip() else None

    texts = {key: text_of(key) for key in FUEL_TEXT_FIELDS}
    for key, value in list(texts.items()):
        if value is not None and not evidence(value, ocr_text):
            texts[key] = None
            dropped.add(key)
            codes.append("not_in_text")

    # date
    parsed, status = parse_date(texts["date_text"])
    refuel_date = None
    if parsed is None:
        if texts["date_text"] is None and "date_text" not in dropped:
            marks["date"], cause["date"] = "missing", "date_missing"
        else:
            marks["date"] = "check"
            cause["date"] = "date_not_in_text" if "date_text" in dropped else "date_" + status if status in ("invalid", "ambiguous") else "date_invalid"
        if status in ("invalid", "ambiguous"):
            codes.append("date_" + status)
    else:
        refuel_date, marks["date"] = parsed.isoformat(), "ok"
        if parsed > today + timedelta(days=FUTURE_DAYS):
            marks["date"], cause["date"] = "check", "date_future"
            codes.append("date_future")

    unit = norm_unit(raw.get("quantity_unit"))
    currency, currency_known = norm_currency(raw.get("currency"))
    # numbers (the EUR-per-litre bands only apply to litres in EUR)
    r = resolve_numbers(texts["quantity_text"], texts["unit_price_text"], texts["total_text"],
                        bands=(unit in ("l", None)) and currency in ("EUR", None) and currency_known)
    q, p, t = r["q"], r["p"], r["t"]
    arith = r["status"] == "fit"
    for name, value, txt in (("liters", q, texts["quantity_text"]), ("unit_price", p, texts["unit_price_text"]),
                             ("total", t, texts["total_text"])):
        if value is not None:
            marks[name] = "ok" if arith else "check"
            if not arith:
                cause[name] = "arith" if r["status"] == "nofit" else "not_computable"
        elif txt is None:
            marks[name], cause[name] = "missing", "missing"
        else:
            marks[name] = "check"
            cause[name] = "ambiguous" if r["status"] == "ambiguous" else "unreadable"
    if r["status"] == "ambiguous":
        codes.append("number_ambiguous")
    elif r["status"] == "nofit":
        codes.append("arithmetic_mismatch")
    elif r["status"] == "incomplete":
        codes.append("arithmetic_not_computable")
    if q is not None and unit in ("l", None) and not 0 < q <= LITRES_MAX:
        marks["liters"], cause["liters"] = "check", "out_of_band"
        codes.append("liters_out_of_band")
    # unit rule: only litres fill litres (and the unit price per litre)
    if unit in ("kWh", "kg", "other"):
        q = p = None
        marks["liters"] = marks["unit_price"] = "missing"
        cause["liters"] = cause["unit_price"] = "unit"
        codes.append("unit_" + unit)
    # currency rule: only EUR fills money; an unrecognised currency string never reaches a code
    if not currency_known:
        p = t = None
        marks["unit_price"] = marks["total"] = "missing"
        cause["unit_price"] = cause["total"] = "currency_missing"
        codes.append("currency_missing")
    elif currency is not None and currency != "EUR":
        p = t = None
        marks["unit_price"] = marks["total"] = "missing"
        cause["unit_price"] = cause["total"] = "currency"
        codes.append("currency_" + currency)
    elif currency is None and (p is not None or t is not None):
        for name in ("unit_price", "total"):
            if marks.get(name) == "ok":
                marks[name], cause[name] = "check", "currency_missing"
        codes.append("currency_missing")
    for name, key in (("liters", "quantity_text"), ("unit_price", "unit_price_text"), ("total", "total_text")):
        if key in dropped:
            marks[name], cause[name] = "check", "not_in_text"
    # country: a country other than SK counts only when its name, code or VAT prefix really occurs in the OCR text
    country = norm_country(raw.get("country_printed"))
    is_foreign = None
    seen_country = None
    country_cause = None
    if country is not None:
        if country_in_text(country, ocr_text):
            seen_country = country
            if country != "SK":
                is_foreign, country_cause = True, "foreign"
                codes.append("foreign_receipt")
        elif country != "SK":
            codes.append("country_not_in_text")
            country_cause = "country_not_in_text"
    marks["country"] = "check" if country_cause else "ok"
    if country_cause:
        cause["country"] = country_cause

    unique_codes = list(dict.fromkeys(codes))
    warnings = []
    for code in unique_codes:
        if code.startswith("currency_") and code != "currency_missing":
            warnings.append({"code": code, "text": CURRENCY_WARNING.format(code=code[len("currency_"):])})
        else:
            warnings.append({"code": code, "text": WARNING_TEXTS[code]})
    reasons = {name: REASON_TEXTS[cause.get(name, "missing" if mark == "missing" else "not_in_text")]
               for name, mark in marks.items() if mark != "ok"}
    shown_currency = currency if currency_known else None
    return {
        "fields": {"refuel_date": refuel_date, "liters": _round(q, 3), "total_price_eur": _round(t, 2),
                   "location_city": clean_city(raw.get("city")), "is_foreign": is_foreign},
        "seen": {"date_text": clean_text(texts["date_text"], SEEN_MAX_CHARS), "quantity_text": clean_text(texts["quantity_text"], SEEN_MAX_CHARS),
                 "unit_price_text": clean_text(texts["unit_price_text"], SEEN_MAX_CHARS), "total_text": clean_text(texts["total_text"], SEEN_MAX_CHARS),
                 "currency": shown_currency, "fuel_type": clean_text(raw.get("fuel_type"), 40), "country_printed": seen_country},
        "marks": marks, "reasons": reasons, "warnings": warnings,
    }


def build_draft(raw: dict, ocr_text: str, today: date, page: int, index: int) -> dict:
    draft = interpret_receipt(raw, ocr_text, today)
    return {"page": page, "index": index, **draft, "possible_duplicate": None}
