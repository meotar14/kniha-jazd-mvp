"""0.8.0 round 2, B1: the CSV customer import uses the validation of POST /customers; a backup never carries NaN/Infinity."""
import json

import pytest

from app import main, models


@pytest.fixture(autouse=True)
def _no_geocoding(monkeypatch):
    def _fail(*args, **kwargs):
        raise RuntimeError("no network in tests")

    monkeypatch.setattr(main, "distance_estimate", _fail)


def _post(client, text: str):
    return client.post("/customers/import-csv", files={"file": ("c.csv", text.encode("utf-8"), "text/csv")})


BAD = ["-3", "0", "inf", "-inf", "1e999", "nan"]


@pytest.mark.parametrize("value", BAD)
def test_import_rejects_invalid_distance_as_a_failed_row(client, seed, db, value):
    r = _post(client, f"name,address,distance_km\nBad Row,Ulica 1 Mesto,{value}\nGood Row,Ulica 2 Mesto,12\n")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["failed"] == 1 and body["created"] == 1
    assert any(e["row"] == 2 and e["reason"].startswith("neplatná vzdialenosť") for e in body["errors"])
    db.expire_all()
    assert db.query(models.Customer).filter(models.Customer.name == "Bad Row").count() == 0
    assert db.query(models.Customer).filter(models.Customer.name == "Good Row").one().distance_from_base_km == 12.0


def test_import_message_is_the_one_of_the_single_route(client, seed):
    single = client.post("/customers", json={"name": "X", "address": "Ulica 1", "distance_from_base_km": 0}).json()["detail"][0]["msg"]
    body = _post(client, "name,address,distance_km\nBad,Ulica 1 Mesto,0\n").json()
    assert single in body["errors"][0]["reason"]


def test_valid_rows_behave_as_before(client, seed, db):
    body = _post(client, "name,address,distance_km\nA,Ulica 1 Mesto,\"12,5\"\nB,Ulica 2 Mesto,99999999\n").json()
    assert body["created"] == 2 and body["failed"] == 0
    db.expire_all()
    assert db.query(models.Customer).filter(models.Customer.name == "A").one().distance_from_base_km == 12.5


@pytest.mark.parametrize("raw", ['"inf"', "1e999", '"nan"'])
def test_single_route_rejects_non_finite_distance(client, seed, raw):
    r = client.post("/customers", content=('{"name":"X","address":"Ulica 1","distance_from_base_km":%s}' % raw).encode(), headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_export_never_emits_nan_or_infinity(client, seed, db):
    db.query(models.Customer).first().distance_from_base_km = float("inf")
    db.commit()
    r = client.get("/backup/export")
    assert r.status_code == 409
    assert "Infinity" not in r.text and ": NaN" not in r.text
    assert "neplatné číslo" in r.json()["detail"]


def _import(client, text: str):
    return client.post("/backup/import", files={"file": ("b.json", text.encode("utf-8"), "application/json")}, data={"replace_existing": "false"})


@pytest.mark.parametrize("token", ["Infinity", "-Infinity", "NaN", "1e999"])
def test_backup_import_rejects_non_finite_numbers_with_400(client, seed, token):
    good = json.loads(client.get("/backup/export").text)
    text = json.dumps(good)
    first = good["customers"][0]["distance_from_base_km"]
    assert f'"distance_from_base_km": {first}' in text
    text = text.replace(f'"distance_from_base_km": {first}', f'"distance_from_base_km": {token}', 1)
    r = _import(client, text)
    assert r.status_code == 400, r.text
    assert "neplatné číslo" in r.json()["detail"]


def test_backup_import_still_accepts_a_normal_export(client, seed):
    r = _import(client, client.get("/backup/export").text)
    assert r.status_code == 200, r.text
