"""0.8.0 round 3b, T1: a database availability failure during a backup import is a 503, a data problem stays the generic 400."""
import json

import pytest
from sqlalchemy.exc import DataError, IntegrityError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app import main

from helpers import add_manual_trips


@pytest.fixture
def backup(client, seed):
    add_manual_trips(client, seed["plan_id"], 2, km=12.5)
    return json.loads(client.get("/backup/export").text)


def _post(client, payload, replace):
    return client.post("/backup/import", files={"file": ("b.json", json.dumps(payload).encode(), "application/json")},
                       data={"replace_existing": "true" if replace else "false"})


def _raiser(exc):
    def boom(*args, **kwargs):
        raise exc
    return boom


DB_DOWN = [
    OperationalError("SELECT 1", {}, Exception("server closed the connection")),
    InterfaceError("SELECT 1", {}, Exception("connection already closed")),
    PoolTimeoutError("QueuePool limit of size 5 overflow 10 reached"),
    TimeoutError("timed out"),
]
DATA_PROBLEM = [
    IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed")),
    DataError("INSERT", {}, Exception("value too long")),
    KeyError("plate_number"),
    ValueError("bad"),
    TypeError("bad"),
    AttributeError("bad"),
]


@pytest.mark.parametrize("replace", [True, False])
@pytest.mark.parametrize("exc", DB_DOWN, ids=lambda e: type(e).__name__)
def test_database_unavailable_answers_503(client, db, backup, monkeypatch, exc, replace):
    monkeypatch.setattr(main, "_full_restore_backup", _raiser(exc))
    monkeypatch.setattr(main, "_merge_backup_sections", _raiser(exc))
    res = _post(client, backup, replace)
    assert res.status_code == 503
    assert res.json() == {"detail": "Databáza neodpovedá, skús to znova. Nič sa nezmenilo."}


@pytest.mark.parametrize("replace", [True, False])
@pytest.mark.parametrize("exc", DATA_PROBLEM, ids=lambda e: type(e).__name__)
def test_data_problem_stays_the_generic_400(client, db, backup, monkeypatch, exc, replace):
    monkeypatch.setattr(main, "_full_restore_backup", _raiser(exc))
    monkeypatch.setattr(main, "_merge_backup_sections", _raiser(exc))
    res = _post(client, backup, replace)
    assert res.status_code == 400
    assert res.json() == {"detail": "Import zálohy zlyhal: súbor zálohy má neplatný obsah. Nič sa nezmenilo."}
