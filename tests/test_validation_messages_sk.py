"""422 validation messages in Slovak: status, `type`, `loc` and the list shape stay as FastAPI returns them; only `msg` is translated.
The page composes one Slovak sentence per error from `detail`."""
import pytest

from ui_helpers import needs_node, run_node

# (id, method, url, json/content, expected type, expected loc, expected Slovak msg)
CASES = [
    ("missing", "post", "/drivers", {}, "missing", ["body", "full_name"], "Hodnota je povinná."),
    ("string_too_short", "post", "/drivers", {"full_name": "a", "license_number": "AB-1"}, "string_too_short", ["body", "full_name"], "Hodnota musí mať aspoň 2 znaky."),
    ("string_too_short_one", "post", "/holidays", {"holiday_date": "2026-01-01", "name": ""}, "string_too_short", ["body", "name"], "Hodnota musí mať aspoň 1 znak."),
    ("string_too_long", "post", "/vehicles", {"plate_number": "X" * 33, "model": "m", "expected_consumption_l_per_100km": 5, "tank_capacity_l": 40}, "string_too_long", ["body", "plate_number"], "Hodnota môže mať najviac 32 znakov."),
    ("greater_than", "post", "/vehicles", {"plate_number": "AB-1", "model": "m", "expected_consumption_l_per_100km": 0, "tank_capacity_l": 40}, "greater_than", ["body", "expected_consumption_l_per_100km"], "Hodnota musí byť väčšia ako 0."),
    ("greater_than_equal", "post", "/month-plans", {"vehicle_id": 1, "driver_id": 1, "year": 2026, "month": 3, "base_address": "Adresa 1", "start_odometer_km": -1}, "greater_than_equal", ["body", "start_odometer_km"], "Hodnota musí byť aspoň 0."),
    ("less_than_equal", "post", "/month-plans", {"vehicle_id": 1, "driver_id": 1, "year": 2026, "month": 13, "base_address": "Adresa 1"}, "less_than_equal", ["body", "month"], "Hodnota môže byť najviac 12."),
    ("less_than_equal_decimal", "post", "/month-plans", {"vehicle_id": 1, "driver_id": 1, "year": 2026, "month": 3, "base_address": "Adresa 1", "private_km_ratio_percent": 90.5}, "less_than_equal", ["body", "private_km_ratio_percent"], "Hodnota môže byť najviac 90."),
    ("int_parsing", "post", "/month-plans", {"vehicle_id": 1, "driver_id": 1, "year": 2026, "month": "abc", "base_address": "Adresa 1"}, "int_parsing", ["body", "month"], "Zadaj celé číslo."),
    ("int_from_float", "post", "/month-plans", {"vehicle_id": 1, "driver_id": 1, "year": 2026, "month": 3.5, "base_address": "Adresa 1"}, "int_from_float", ["body", "month"], "Zadaj celé číslo."),
    ("float_parsing", "post", "/vehicles", {"plate_number": "AB-1", "model": "m", "expected_consumption_l_per_100km": "abc", "tank_capacity_l": 40}, "float_parsing", ["body", "expected_consumption_l_per_100km"], "Zadaj číslo."),
    ("float_type", "post", "/customers", {"name": "N", "address": "Adresa 1", "distance_from_base_km": None}, "float_type", ["body", "distance_from_base_km"], "Zadaj číslo."),
    ("int_type", "post", "/vehicles/bulk-delete", {"ids": [None]}, "int_type", ["body", "ids", 0], "Zadaj celé číslo."),
    ("bool_parsing", "post", "/vehicles", {"plate_number": "AB-1", "model": "m", "expected_consumption_l_per_100km": 5, "tank_capacity_l": 40, "use_custom_customer_catalog": "možno"}, "bool_parsing", ["body", "use_custom_customer_catalog"], "Zadaj áno alebo nie."),
    ("date_from_datetime_parsing", "post", "/holidays", {"holiday_date": "nie je dátum", "name": "Sviatok"}, "date_from_datetime_parsing", ["body", "holiday_date"], "Zadaj platný dátum."),
    ("string_type", "post", "/drivers", {"full_name": 5, "license_number": "AB-1"}, "string_type", ["body", "full_name"], "Zadaj text."),
    ("too_short", "post", "/vehicles/bulk-delete", {"ids": []}, "too_short", ["body", "ids"], "Zoznam musí mať aspoň 1 položku."),
    ("list_type", "post", "/vehicles/bulk-delete", {"ids": "x"}, "list_type", ["body", "ids"], "Zadaj zoznam."),
    ("literal_error", "get", "/customers?sort_by=hocico", None, "literal_error", ["query", "sort_by"], "Povolené hodnoty: name, distance, created_at alebo updated_at."),
    ("query_int_parsing", "get", "/holidays?year=abc", None, "int_parsing", ["query", "year"], "Zadaj celé číslo."),
    ("model_attributes_type", "post", "/drivers", "text", "model_attributes_type", ["body"], "Zadané údaje majú neplatný tvar."),
]


def _request(client, method, url, body):
    if method == "get":
        return client.get(url)
    return client.post(url, json=body)


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_each_mapped_error_type_has_a_slovak_message_and_keeps_type_and_loc(client, seed, case):
    _id, method, url, body, err_type, loc, msg = case
    r = _request(client, method, url, body)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list) and detail
    first = detail[0]
    assert first["type"] == err_type
    assert first["loc"] == loc
    assert first["msg"] == msg


def test_the_response_shape_is_the_fastapi_default_except_msg(client, seed):
    r = client.post("/vehicles", json={"plate_number": "X", "model": "m", "expected_consumption_l_per_100km": 5, "tank_capacity_l": 40})
    assert r.status_code == 422
    assert list(r.json()) == ["detail"]
    err = r.json()["detail"][0]
    # 0.8.0 (B9): `input` and `ctx` are dropped on purpose, they echo what was submitted (a rejected password).
    # The page reads only `loc` and `msg`. The check is as strict as before: the exact key set.
    assert set(err) == {"type", "loc", "msg"}
    assert err["type"] == "string_too_short" and err["loc"] == ["body", "plate_number"]
    assert err["msg"] == "Hodnota musí mať aspoň 2 znaky."


def test_several_errors_keep_the_list_and_translate_each(client, seed):
    r = client.post("/vehicles", json={"plate_number": "X", "model": "", "expected_consumption_l_per_100km": 0, "tank_capacity_l": 40})
    detail = r.json()["detail"]
    assert [e["loc"][-1] for e in detail] == ["plate_number", "model", "expected_consumption_l_per_100km"]
    assert all(not any(w in e["msg"] for w in ("String", "should", "Input", "Field")) for e in detail)


def test_no_english_validation_text_reaches_the_user(client, seed):
    for _id, method, url, body, *_rest in CASES:
        r = _request(client, method, url, body)
        text = " ".join(e["msg"] for e in r.json()["detail"])
        for english in ("should", "Input", "Field required", "Value error", "valid"):
            assert english not in text, (url, text)


def test_slovak_plural_forms_of_characters_and_items():
    """Only 1, 2, 3, 4 themselves take a special form; 11 to 14, 21, 22, 24, 32, 101 ... take the genitive plural."""
    from app.main import _plural_sk, _translate_validation_error

    word = lambda n: _plural_sk(n, "znak", "znaky", "znakov")
    expected = {0: "znakov", 1: "znak", 2: "znaky", 3: "znaky", 4: "znaky", 5: "znakov", 11: "znakov", 12: "znakov", 14: "znakov",
                15: "znakov", 21: "znakov", 22: "znakov", 24: "znakov", 25: "znakov", 32: "znakov", 64: "znakov", 100: "znakov", 101: "znakov", 102: "znakov"}
    assert {n: word(n) for n in expected} == expected
    short = lambda n: _translate_validation_error({"type": "string_too_short", "ctx": {"min_length": n}, "msg": "x"})
    assert short(1) == "Hodnota musí mať aspoň 1 znak."
    assert short(3) == "Hodnota musí mať aspoň 3 znaky."
    assert short(5) == "Hodnota musí mať aspoň 5 znakov."
    assert short(21) == "Hodnota musí mať aspoň 21 znakov."
    assert short(22) == "Hodnota musí mať aspoň 22 znakov."
    long_ = lambda n: _translate_validation_error({"type": "string_too_long", "ctx": {"max_length": n}, "msg": "x"})
    assert long_(256) == "Hodnota môže mať najviac 256 znakov."
    assert long_(64) == "Hodnota môže mať najviac 64 znakov."
    assert long_(1) == "Hodnota môže mať najviac 1 znak."
    items = lambda n: _translate_validation_error({"type": "too_short", "ctx": {"min_length": n, "field_type": "List", "actual_length": 0}, "msg": "x"})
    assert [items(n) for n in (1, 2, 5, 22)] == [
        "Zoznam musí mať aspoň 1 položku.", "Zoznam musí mať aspoň 2 položky.", "Zoznam musí mať aspoň 5 položiek.", "Zoznam musí mať aspoň 22 položiek."]


def test_real_limits_of_the_schemas_read_correctly(client, seed):
    r = client.post("/vehicles", json={"plate_number": "X" * 33, "model": "m", "expected_consumption_l_per_100km": 5, "tank_capacity_l": 40})
    assert r.json()["detail"][0]["msg"] == "Hodnota môže mať najviac 32 znakov."
    r = client.post("/drivers", json={"full_name": "Meno Priezvisko", "license_number": "L" * 65})
    assert r.json()["detail"][0]["msg"] == "Hodnota môže mať najviac 64 znakov."


def test_a_broken_error_never_turns_a_422_into_a_500():
    from app.main import _translate_validation_error

    for bad in (
        {"type": "greater_than", "ctx": {"gt": "abc"}, "msg": "x"},
        {"type": "string_too_short", "ctx": {"min_length": "many"}, "msg": "x"},
        {"type": "string_too_long", "ctx": None, "msg": "x"},
        {"type": "too_short", "ctx": {"min_length": None}, "msg": "x"},
        {"type": "less_than_equal", "ctx": {"le": object()}, "msg": "x"},
        {"type": "literal_error", "ctx": None, "msg": "x"},
        {"msg": "no type at all"},
    ):
        assert _translate_validation_error(bad) == "Neplatná hodnota."


def test_the_handler_survives_a_translation_failure(client, seed, monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "_plural_sk", lambda *a, **k: 1 / 0)
    r = client.post("/drivers", json={"full_name": "a", "license_number": "AB-1"})
    assert r.status_code == 422
    assert r.json()["detail"][0]["msg"] == "Neplatná hodnota."
    assert r.json()["detail"][0]["loc"] == ["body", "full_name"]


def test_limits_use_a_decimal_comma():
    from app.main import _translate_validation_error

    assert _translate_validation_error({"type": "greater_than", "ctx": {"gt": 0.5}, "msg": "x"}) == "Hodnota musí byť väčšia ako 0,5."
    assert _translate_validation_error({"type": "less_than_equal", "ctx": {"le": 12.0}, "msg": "x"}) == "Hodnota môže byť najviac 12."
    assert _translate_validation_error({"type": "greater_than_equal", "ctx": {"ge": 2020}, "msg": "x"}) == "Hodnota musí byť aspoň 2020."


def test_unknown_types_fall_back_to_a_generic_slovak_text():
    from app.main import _translate_validation_error

    assert _translate_validation_error({"type": "some_future_type", "msg": "Whatever English text"}) == "Neplatná hodnota."
    assert _translate_validation_error({"type": "string_pattern_mismatch", "ctx": {"pattern": "x"}, "msg": "English"}) == "Neplatná hodnota."


def test_types_without_a_route_and_validator_errors_use_the_generic_text():
    from app.main import _translate_validation_error

    for kind in ("value_error", "assertion_error", "too_long", "less_than", "date_from_datetime_inexact", "dict_type", "model_type"):
        assert _translate_validation_error({"type": kind, "ctx": {"lt": 1, "max_length": 2}, "msg": "Value error, Dátum do nesmie byť skôr"}) == "Neplatná hodnota."


def test_http_exceptions_of_the_app_are_unchanged(client, seed):
    r = client.get("/vehicles/99999/nothing")
    assert r.status_code == 404
    r = client.delete("/vehicles/99999")
    assert r.status_code == 404 and r.json() == {"detail": "Vozidlo sa nenašlo"}


# ---- the page ----

# 0.8.0: callApi and uploadLogo send through apiFetch and build errors with apiFailure, so they are cut out with them (list only; no assertion changed).
PAGE_FUNCS = ["FIELD_LABELS_SK", "fieldLabelSk", "validationDetailText", "apiErrorText", "readApiPayload", "apiFetch", "apiFailure", "callApi"]

STUB_FETCH = """
let reply;
const fetch = async () => ({ ok: false, status: 422, text: async () => JSON.stringify(reply) });
"""


@needs_node
def test_page_composes_one_slovak_sentence_per_error_for_a_list_detail():
    out = run_node(
        STUB_FETCH,
        PAGE_FUNCS,
        """
        reply = { detail: [
          { type: "string_too_short", loc: ["body", "start_address"], msg: "Hodnota musí mať aspoň 3 znaky.", input: "ab", ctx: { min_length: 3 }, url: "u" },
          { type: "greater_than", loc: ["body", "expected_consumption_l_per_100km"], msg: "Hodnota musí byť väčšia ako 0.", input: 0, ctx: { gt: 0 }, url: "u" },
          { type: "less_than_equal", loc: ["body", "month"], msg: "Hodnota môže byť najviac 12.", input: 13 },
        ] };
        let message = "";
        try { await callApi("/trips", "POST", { a: 1 }); } catch (e) { message = e.message; }
        console.log(JSON.stringify({ message }));
        """,
    )
    assert out["message"] == (
        "Chyba 422: Štartová adresa: hodnota musí mať aspoň 3 znaky. "
        "Spotreba (l/100\u00a0km): hodnota musí byť väčšia ako 0. "
        "Mesiac: hodnota môže byť najviac 12."
    )
    assert "{" not in out["message"] and "[" not in out["message"]


@needs_node
def test_page_never_shows_a_bare_english_identifier_for_an_unknown_field():
    out = run_node(
        STUB_FETCH,
        PAGE_FUNCS,
        """
        reply = { detail: [ { type: "missing", loc: ["body", "some_new_field"], msg: "Hodnota je povinná." } ] };
        let message = "";
        try { await callApi("/x", "POST", { a: 1 }); } catch (e) { message = e.message; }
        console.log(JSON.stringify({ message }));
        """,
    )
    assert out["message"] == "Chyba 422: Pole formulára: hodnota je povinná."
    assert "some_new_field" not in out["message"]


@needs_node
def test_page_keeps_string_details_and_the_error_prefix():
    out = run_node(
        STUB_FETCH,
        PAGE_FUNCS,
        """
        reply = { detail: "Vozidlo sa nenašlo" };
        let message = "";
        try { await callApi("/x"); } catch (e) { message = e.message; }
        console.log(JSON.stringify({ message }));
        """,
    )
    assert out["message"] == "Chyba 422: Vozidlo sa nenašlo"


@needs_node
def test_page_sentence_has_no_field_prefix_when_loc_names_no_field_and_note_has_its_form_label():
    out = run_node(
        STUB_FETCH,
        PAGE_FUNCS,
        """
        const run = async (detail) => { reply = { detail }; try { await callApi("/x", "POST", { a: 1 }); } catch (e) { return e.message; } };
        console.log(JSON.stringify([
          await run([{ type: "json_invalid", loc: ["body"], msg: "Údaje nie sú platný JSON." }]),
          await run([{ type: "int_type", loc: ["body", 0], msg: "Zadaj celé číslo." }]),
          await run([{ type: "string_too_long", loc: ["body", "note"], msg: "Hodnota môže mať najviac 256 znakov." }]),
          await run([]),
          await run({ code: 7 }),
        ]));
        """,
    )
    assert out == [
        "Chyba 422: Údaje nie sú platný JSON.",
        "Chyba 422: Zadaj celé číslo.",
        "Chyba 422: Účel cesty / poznámka: hodnota môže mať najviac 256 znakov.",
        "Chyba 422: []",
        'Chyba 422: {"code":7}',
    ]


UPLOAD_STUBS = """
let shown = null, failed = null;
const fileInput = { files: [{ name: "logo.png" }] };
const document = { getElementById: () => fileInput };
class FormData { append() {} }
const showError = (e) => { failed = String((e && e.message) || e); };
const show = () => {}; const applySettingsToHeader = () => {};
const s_company_logo = { value: "" }; let settingsCache = null;
let fetchReply;
const fetch = async () => fetchReply;
"""


@needs_node
def test_upload_with_a_non_json_error_body_gives_a_slovak_error_not_a_syntax_error():
    out = run_node(
        UPLOAD_STUBS,
        PAGE_FUNCS + ["uploadLogo"],
        """
        const results = [];
        for (const [status, body] of [[413, "<html><body><h1>413 Request Entity Too Large</h1></body></html>"], [502, ""], [400, "Too big"],
                                      [400, JSON.stringify({ detail: "Súbor s logom je prázdny" })],
                                      [422, JSON.stringify({ detail: [{ type: "missing", loc: ["body", "file"], msg: "Hodnota je povinná." }] })]]) {
          fetchReply = { ok: false, status, text: async () => body, json: async () => JSON.parse(body) };
          failed = null;
          await uploadLogo();
          results.push(failed);
        }
        console.log(JSON.stringify(results));
        """,
    )
    assert out == [
        "Chyba 413: Server vrátil neočakávanú odpoveď.",
        "Chyba 502: Server vrátil neočakávanú odpoveď.",
        # 0.8.0 FIXES-PAGE (Y4): answers 400, 404 and 409 come without the "Chyba <status>:" prefix (the owner's K73 wish for plain Slovak sentences);
        # only the two 400 lines changed, every other status keeps its prefix.
        "Too big",
        "Súbor s logom je prázdny",
        "Chyba 422: Súbor: hodnota je povinná.",
    ]


def test_no_page_call_reads_a_response_with_res_json_before_checking_it():
    from ui_helpers import inline_script

    assert "res.json()" not in inline_script()
