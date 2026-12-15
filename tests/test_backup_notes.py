"""Backup import and the purpose label recognise both forms of the notes the generator writes (old: no diacritics)."""
from datetime import date

import pytest

from app import models
from app.backup import _note_group, _trip_identity
from app.exports import trip_purpose_label
from helpers import backup_file

OLD_AUTO, NEW_AUTO = "Automaticky generovana jazda", "Automaticky generovaná jazda"
OLD_PRIV, NEW_PRIV = "Sukromna jazda", "Súkromná jazda"


def _add(db, seed, day, note, generated, private, customer_id=None):
    db.add(models.Trip(month_plan_id=seed["plan_id"], trip_date=date(2026, 3, day), start_address="A", end_address="B", distance_km=10.0,
                       generated=generated, is_private=private, note=note, customer_id=customer_id))
    db.commit()


def _trips_payload(client):
    return client.get("/backup/export", params={"sections": ["trips"]}).json()


def _merge(client, payload):
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "false", "sections": ["trips"]})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("stored,incoming", [((OLD_AUTO, OLD_PRIV), (NEW_AUTO, NEW_PRIV)), ((NEW_AUTO, NEW_PRIV), (OLD_AUTO, OLD_PRIV))])
def test_merge_import_adds_no_duplicates_across_note_forms(client, seed, db, stored, incoming):
    _add(db, seed, 2, stored[0], True, False)
    _add(db, seed, 3, stored[1], True, True)
    payload = _trips_payload(client)
    for trip in payload["trips"]:
        trip["note"] = incoming[0] if trip["is_private"] is False else incoming[1]
    _merge(client, payload)
    assert db.query(models.Trip).count() == 2


def test_merge_import_still_adds_a_trip_with_a_different_note(client, seed, db):
    _add(db, seed, 2, OLD_AUTO, True, False)
    payload = _trips_payload(client)
    payload["trips"][0]["note"] = NEW_AUTO + " (ručne upravená)"
    _merge(client, payload)
    assert db.query(models.Trip).count() == 2


def test_replace_import_keeps_the_customer_link_when_the_stored_note_is_in_the_other_form(client, seed, db):
    _add(db, seed, 2, OLD_AUTO, True, False, customer_id=seed["customer_ids"][1])
    payload = _trips_payload(client)
    payload["trips"][0]["note"] = NEW_AUTO
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ["customers", "trips"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    trip = db.query(models.Trip).one()
    assert trip.note == NEW_AUTO and trip.customer_id == seed["customer_ids"][1]


def test_note_group_and_identity_helper():
    assert _note_group(OLD_AUTO) == _note_group(NEW_AUTO) == ("generated-note", "auto")
    assert _note_group(OLD_PRIV) == _note_group(NEW_PRIV) == ("generated-note", "private")
    assert _note_group("linked") == ("note", "linked") and _note_group(None) == ("note", None)
    assert _note_group("auto") != _note_group(OLD_AUTO) and _note_group("private") != _note_group(OLD_PRIV)
    trip = {"distance_km": 1, "generated": True, "is_private": False}
    assert _trip_identity(1, {**trip, "note": OLD_AUTO}, None, None) == _trip_identity(1, {**trip, "note": NEW_AUTO}, None, None)


@pytest.mark.parametrize("suffix", ["", " (upravené)", " 2026-03"])
def test_purpose_label_treats_a_note_containing_the_automatic_text_as_automatic(suffix):
    customer = models.Customer(name="Zákazník X", address="Y", distance_from_base_km=1.0)

    def label(note):
        return trip_purpose_label(models.Trip(month_plan_id=1, trip_date=date(2026, 3, 1), start_address="A", end_address="B", distance_km=1.0,
                                              generated=True, is_private=False, customer=customer, note=note))

    for note in (OLD_AUTO + suffix, NEW_AUTO + suffix, "auto-generated" + suffix):
        assert label(note) == "Cesta k zákazníkovi: Zákazník X", note
    # a manual (not generated) trip keeps its own note
    manual = models.Trip(month_plan_id=1, trip_date=date(2026, 3, 1), start_address="A", end_address="B", distance_km=1.0, generated=False, is_private=False, note=OLD_AUTO + suffix)
    assert trip_purpose_label(manual) == (OLD_AUTO + suffix).strip()


@pytest.mark.parametrize("note", ["auto", "private"])
def test_a_manual_note_equal_to_a_group_name_is_not_duplicated_by_merge(client, seed, db, note):
    _add(db, seed, 2, note, False, False)
    payload = _trips_payload(client)
    assert payload["trips"][0]["note"] == note
    _merge(client, payload)
    _merge(client, payload)
    assert db.query(models.Trip).count() == 1
