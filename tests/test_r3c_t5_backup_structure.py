"""0.8.0 round 3c, T5: strict backup structure before anything is written (no "" or {} section wiping a table, no 500 on meta.sections)."""
import copy
import hashlib
import json

import pytest

from app import backup
from helpers import add_manual_trips

SECTIONS = list(backup.BACKUP_SECTIONS)
BAD_LIST_VALUES = ["", {}, "x", 5, None, [1], [{}, 3]]
MODES = [("full", True, SECTIONS), ("partial_replace", True, None), ("merge", False, None)]


@pytest.fixture
def exported(client, seed):
    add_manual_trips(client, seed["plan_id"], 3, km=12.5)
    return json.loads(client.get("/backup/export").text)


def _state(client):
    data = json.loads(client.get("/backup/export").text)
    data.pop("exported_at", None)
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _post(client, payload, replace, sections=None):
    data = {"replace_existing": "true" if replace else "false"}
    if sections:
        data["sections"] = ",".join(sections)
    return client.post("/backup/import", files={"file": ("b.json", json.dumps(payload).encode(), "application/json")}, data=data)


@pytest.mark.parametrize("mode,replace,sections", MODES, ids=[m[0] for m in MODES])
@pytest.mark.parametrize("section", [s for s in SECTIONS if s != "settings"])
@pytest.mark.parametrize("bad", BAD_LIST_VALUES, ids=repr)
def test_bad_section_shape_is_refused_and_db_unchanged(client, exported, mode, replace, sections, section, bad):
    payload = copy.deepcopy(exported)
    payload[section] = bad
    before = _state(client)
    res = _post(client, payload, replace, sections or [section])
    assert res.status_code == 400, res.text
    assert "Nič sa nezmenilo." in res.json()["detail"] and section in res.json()["detail"]
    assert _state(client) == before


def test_messages(client, exported):
    payload = copy.deepcopy(exported); payload["trips"] = ""
    assert _post(client, payload, True).json()["detail"] == "Súbor zálohy: sekcia trips musí byť zoznam záznamov. Nič sa nezmenilo."
    payload["trips"] = [{}, {}, 3]
    assert _post(client, payload, True).json()["detail"] == "Súbor zálohy: v sekcii trips je riadok 3 bez záznamu. Nič sa nezmenilo."


@pytest.mark.parametrize("bad", ["x", 5, [1], True])
def test_settings_must_be_an_object(client, exported, bad):
    payload = copy.deepcopy(exported); payload["settings"] = bad
    before = _state(client)
    assert _post(client, payload, True).status_code == 400
    assert _state(client) == before


@pytest.mark.parametrize("bad", [5, True, "trips", {}, [1], ["trips", 2]], ids=repr)
def test_meta_sections_not_a_list_is_a_400_never_a_500(client, exported, bad):
    payload = copy.deepcopy(exported); payload["meta"]["sections"] = bad
    before = _state(client)
    res = _post(client, payload, False)
    assert res.status_code == 400, res.text
    assert res.json()["detail"] == "Súbor zálohy: meta.sections musí byť zoznam. Nič sa nezmenilo."
    assert _state(client) == before


def test_real_export_round_trips_in_every_mode(client, exported):
    before = _state(client)
    assert _post(client, exported, True).status_code == 200
    assert _state(client) == before
    assert _post(client, exported, False).status_code == 200
    assert _post(client, exported, True, ["trips", "refuels"]).status_code == 200
    assert _state(client) == before


def test_empty_lists_are_a_legitimate_full_restore(client, exported):
    payload = copy.deepcopy(exported)
    for s in ("trips", "refuels"):
        payload[s] = []
    res = _post(client, payload, True)
    assert res.status_code == 200, res.text
    assert json.loads(client.get("/backup/export").text)["trips"] == []


def test_old_backup_without_holidays_is_accepted(client, exported):
    payload = copy.deepcopy(exported); payload.pop("holidays")
    assert _post(client, payload, True).status_code == 200
