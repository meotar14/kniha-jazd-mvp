"""0.7.0 B3: the customer CSV import has a size limit and a row limit, both answered in Slovak before anything is written
or geocoded. A file within the limits imports as before."""
from app import main, models


def _post(client, content: bytes):
    return client.post("/customers/import-csv", files={"file": ("c.csv", content, "text/csv")})


def _csv(rows: int) -> bytes:
    lines = ["name,address,distance_km"] + [f"Firma {i},Ulica {i} Mesto,{i % 90 + 1}" for i in range(rows)]
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_limits_are_two_megabytes_and_a_thousand_rows():
    assert main.CSV_IMPORT_MAX_BYTES == 2 * 1024 * 1024 and main.CSV_IMPORT_MAX_ROWS == 1000


def test_file_over_the_size_limit_is_413_and_writes_nothing(client, seed, db):
    before = db.query(models.Customer).count()
    r = _post(client, b"name,address,distance_km\n" + b"x" * (main.CSV_IMPORT_MAX_BYTES + 1))
    assert r.status_code == 413, r.text
    assert r.json()["detail"] == "Súbor CSV je príliš veľký, najviac je 2 MB", r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before


def test_more_than_1000_data_rows_is_422_and_writes_nothing(client, seed, db):
    before = db.query(models.Customer).count()
    r = _post(client, _csv(1001))
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Súbor CSV má príliš veľa riadkov (viac ako 1000), najviac je 1000 dátových riadkov", r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before


def test_exactly_1000_rows_still_imports(client, seed, db):
    before = db.query(models.Customer).count()
    r = _post(client, _csv(1000))
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1000 and r.json()["failed"] == 0, r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before + 1000


def test_delimiter_vote_ignores_delimiters_inside_quotes(client, seed, db):
    """0.7.0 B9: a header with two commas inside quotes and two real semicolons tied on raw counts and the comma won;
    the quotes decide (the page vote is quote-aware too)."""
    content = '"Názov, s.r.o.";"Adresa, mesto";distance_km\n"Firma, s.r.o.";"Ulica 1, Mesto";12\n'.encode("utf-8")
    r = client.post(
        "/customers/import-csv",
        files={"file": ("c.csv", content, "text/csv")},
        data={"name_column": "Názov, s.r.o.", "address_column": "Adresa, mesto"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["detected_columns"] == ["Názov, s.r.o.", "Adresa, mesto", "distance_km"], body
    assert body["created"] == 1 and body["failed"] == 0, body
    row = db.query(models.Customer).filter(models.Customer.name == "Firma, s.r.o.").one()
    assert row.address == "Ulica 1, Mesto" and row.distance_from_base_km == 12


# ---- Round 1 (R1 encoding, R2 delimiter by csv.reader, R3 incremental row count) ----

NOT_UTF8 = "Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“."


def test_r1_cp1250_file_is_400_with_the_reason_and_writes_nothing(client, seed, db):
    before = db.query(models.Customer).count()
    content = "Názov;Adresa\nŽilinská šunka čaj ľad;Ulica 1, Mesto\n".encode("cp1250")
    r = _post(client, content)
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == NOT_UTF8, r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before


def _detected(client, header_line: str):
    content = (header_line + "\n").encode("utf-8")
    return client.post("/customers/import-csv", files={"file": ("c.csv", content, "text/csv")})


def test_r2_delimiter_chosen_by_csv_reader_field_count(client, seed):
    r = client.post(
        "/customers/import-csv",
        files={"file": ("c.csv", '"Názov, s.r.o.";Adresa\n"Firma, s.r.o.";Ulica 1\n'.encode(), "text/csv")},
        data={"name_column": "Názov, s.r.o.", "address_column": "Adresa"},
    )
    assert r.status_code == 200 and r.json()["detected_columns"] == ["Názov, s.r.o.", "Adresa"], r.text
    assert _detected(client, "name,address").json()["detected_columns"] == ["name", "address"]
    assert _detected(client, "name;address").json()["detected_columns"] == ["name", "address"]
    # one column: tie, comma
    r = _detected(client, "name")
    assert r.status_code == 400, r.text
    # tie (2 vs 2 fields): comma wins; the old regex vote picked ";" here
    r = _detected(client, 'ab"c,d"e;f,name')
    assert r.status_code == 400 and "name/nazov" in r.json()["detail"], r.text


def test_r2_tie_goes_to_comma_and_quote_in_the_middle_is_literal(client, seed):
    # comma gives ['ab"c', 'd"e;f'], semicolon gives ['ab"c,d"e', 'f']: 2:2, comma wins
    r = _detected(client, 'ab"c,d"e;f')
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "Súbor CSV musí obsahovať stĺpce name/nazov a address/adresa", r.text
    r = client.post(
        "/customers/import-csv",
        files={"file": ("c.csv", 'ab"c,d"e;f\nx,y\n'.encode(), "text/csv")},
        data={"name_column": 'ab"c', "address_column": 'd"e;f'},
    )
    assert r.status_code == 200 and r.json()["detected_columns"] == ['ab"c', 'd"e;f'], r.text


def test_r2_unterminated_quote_does_not_crash(client, seed):
    r = _detected(client, '"Názov;Adresa')
    assert r.status_code == 400, r.text


def test_r3_row_limit_message_does_not_pin_a_count_and_rows_are_counted_incrementally(client, seed, db):
    before = db.query(models.Customer).count()
    r = _post(client, _csv(1500))
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Súbor CSV má príliš veľa riadkov (viac ako 1000), najviac je 1000 dátových riadkov", r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before
