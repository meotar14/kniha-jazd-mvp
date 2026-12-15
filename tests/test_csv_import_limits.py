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
    assert r.json()["detail"] == "Súbor CSV má príliš veľa riadkov (1001), najviac je 1000 dátových riadkov", r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before


def test_exactly_1000_rows_still_imports(client, seed, db):
    before = db.query(models.Customer).count()
    r = _post(client, _csv(1000))
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1000 and r.json()["failed"] == 0, r.json()
    db.expire_all()
    assert db.query(models.Customer).count() == before + 1000
