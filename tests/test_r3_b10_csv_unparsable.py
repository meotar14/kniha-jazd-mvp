"""0.8.0 round 3, B10: an unreadable distance in the CSV import is a failed row, the geocoding estimate is only for an empty cell."""
import pytest

from app import main, models


@pytest.fixture
def estimator(monkeypatch):
    calls = []

    def _ok(base, address):
        calls.append(address)
        return {"one_way_km": 33.0}

    monkeypatch.setattr(main, "distance_estimate", _ok)
    return calls


def _post(client, text):
    return client.post("/customers/import-csv", files={"file": ("c.csv", text.encode(), "text/csv")}).json()


def test_unparsable_distance_is_failed_not_estimated_new_customer(client, seed, db, estimator):
    body = _post(client, "name,address,distance_km\nNew One,Ulica 1 Mesto,abc\n")
    assert body["failed"] == 1 and body["created"] == 0
    assert body["errors"] == [{"row": 2, "reason": "neplatná vzdialenosť: abc"}]
    assert estimator == []  # the estimator was NOT called
    db.expire_all()
    assert db.query(models.Customer).filter(models.Customer.name == "New One").count() == 0


def test_unparsable_distance_does_not_overwrite_an_existing_customer(client, seed, db, estimator):
    c = db.query(models.Customer).first()
    before = c.distance_from_base_km
    body = _post(client, f"name,address,distance_km\n{c.name},{c.address},12x\n")
    assert body["failed"] == 1 and body["updated"] == 0 and estimator == []
    db.expire_all()
    assert db.get(models.Customer, c.id).distance_from_base_km == before


def test_empty_cell_still_uses_the_estimate(client, seed, db, estimator):
    body = _post(client, "name,address,distance_km\nEmpty One,Ulica 2 Mesto,\n")
    assert body["created"] == 1 and body["failed"] == 0 and estimator == ["Ulica 2 Mesto"]
    db.expire_all()
    assert db.query(models.Customer).filter(models.Customer.name == "Empty One").one().distance_from_base_km == 33.0
