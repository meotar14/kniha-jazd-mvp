"""0.8.0 X4: customer CSV import. Duplicates inside one file, over-long fields and the true number of problem rows."""
import pytest

from app import main, models


@pytest.fixture(autouse=True)
def _no_geocoding(monkeypatch):
    def _fail(*args, **kwargs):
        raise RuntimeError("no network in tests")

    monkeypatch.setattr(main, "distance_estimate", _fail)


def _post(client, text: str):
    return client.post("/customers/import-csv", files={"file": ("c.csv", text.encode("utf-8"), "text/csv")})


MIXED = (
    "name,address,distance_km\n"
    "Alfa,Ulica 1 Mesto,10\n"              # row 2 ok
    "Alfa,Ulica 1 Mesto,12\n"              # row 3 duplicate in the file
    f"{'N' * 129},Ulica 2 Mesto,5\n"       # row 4 name too long
    f"Beta,{'A' * 257},5\n"                # row 5 address too long
    "Gama,Ulica 3 Mesto,abc\n"             # row 6 bad distance (no base address -> failed, 2 entries)
    ",Ulica 4 Mesto,5\n"                   # row 7 missing name
    "Delta,Ulica 5 Mesto,7\n"              # row 8 ok
)


def test_duplicate_inside_one_file_is_skipped_with_a_reason(client, seed, db):
    before = db.query(models.Customer).count()
    r = _post(client, MIXED)
    assert r.status_code == 200, r.text
    body = r.json()
    db.expire_all()
    assert db.query(models.Customer).filter(models.Customer.name == "Alfa").count() == 1
    assert db.query(models.Customer).count() == before + 2  # Alfa and Delta
    reasons = {(e["row"], e["reason"]) for e in body["errors"]}
    assert (3, "duplicita v súbore") in reasons
    assert body["created"] == 2 and body["updated"] == 0


def test_too_long_fields_are_row_errors_not_a_500_and_good_rows_stay(client, seed, db):
    body = _post(client, MIXED).json()
    reasons = {(e["row"], e["reason"]) for e in body["errors"]}
    assert (4, "názov je dlhší ako 128 znakov") in reasons
    assert (5, "adresa je dlhšia ako 256 znakov") in reasons
    db.expire_all()
    assert {c.name for c in db.query(models.Customer).all()} >= {"Alfa", "Delta"}


def test_problem_rows_counts_rows_not_entries(client, seed):
    body = _post(client, MIXED).json()
    # rows 3,4,5,6,7 are problems. Round 3 B10: row 6 (unreadable distance) used to give two entries (bad distance, then
    # "no estimate"); an unreadable distance is now simply a failed row with ONE entry, so entries == rows here
    assert len(body["errors"]) == 5
    assert body["errors_total"] == 5
    assert body["problem_rows"] == 5
    assert body["failed"] == 5
    assert {"created", "updated", "failed", "errors", "detected_columns", "used_mapping"} <= set(body)


def test_problem_rows_is_the_true_total_when_only_100_entries_are_listed(client, seed):
    lines = ["name,address,distance_km"] + [f",Ulica {i} Mesto,5" for i in range(300)]
    body = _post(client, "\n".join(lines) + "\n").json()
    assert len(body["errors"]) == 100
    assert body["problem_rows"] == 300 and body["failed"] == 300
    assert body["errors_total"] == 300


def test_duplicate_of_a_database_row_is_still_an_update(client, seed, db):
    db.add(models.Customer(name="Alfa", address="Ulica 1 Mesto", distance_from_base_km=1))
    db.commit()
    body = _post(client, "name,address,distance_km\nAlfa,Ulica 1 Mesto,10\n").json()
    assert body["updated"] == 1 and body["created"] == 0 and body["problem_rows"] == 0
