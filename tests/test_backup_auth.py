"""0.8.0 B8: the auth tables (users, sessions) are not part of the backup; restores never touch them."""
import json

import pytest
from sqlalchemy import select, text

from app import backup, models
from auth_helpers import USER_PASSWORD, anon_client, logged_in_client, make_user
from helpers import add_manual_trips, backup_file, table_counts

ALL_SECTIONS = ["settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays"]


def _auth_state(db):
    db.expire_all()
    users = [(u.id, u.name, u.password_hash, u.role, u.is_active) for u in db.execute(select(models.User).order_by(models.User.id)).scalars()]
    sess = sorted(r.token_hash for r in db.execute(select(models.AuthSession)).scalars())
    return users, sess


def test_auth_tables_are_not_backup_sections():
    assert "users" not in backup.BACKUP_SECTIONS and "sessions" not in backup.BACKUP_SECTIONS
    assert set(backup.BACKUP_SECTIONS) == set(ALL_SECTIONS)


def test_export_contains_neither_auth_table_nor_a_hash(client, seed, db):
    make_user(db, "anna")
    add_manual_trips(client, seed["plan_id"], 2)
    for params in ({}, {"sections": ALL_SECTIONS}, {"sections": ["users", "sessions", "trips"]}):
        r = client.get("/backup/export", params=params)
        assert r.status_code == 200
        payload = r.json()
        assert "users" not in payload and "sessions" not in payload
        assert "users" not in payload["meta"]["sections"] and "sessions" not in payload["meta"]["sections"]
        assert "scrypt$" not in r.text and "password_hash" not in r.text and "token_hash" not in r.text and "anna" not in r.text


def _full_payload(client, seed, db):
    add_manual_trips(client, seed["plan_id"], 3)
    db.execute(text("UPDATE vehicles SET default_driver_id = NULL"))
    db.commit()
    payload = client.get("/backup/export", params={"sections": ALL_SECTIONS}).json()
    payload.pop("exported_at", None)
    payload["vehicles"][0]["default_driver_id"] = None
    return payload


def test_full_restore_leaves_users_and_sessions_untouched(client, seed, db):
    make_user(db, "anna")
    session_client = logged_in_client("anna", USER_PASSWORD)
    before = _auth_state(db)
    payload = _full_payload(client, seed, db)
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS})
    assert r.status_code == 200 and r.json()["mode"] == "replace_all", r.text
    assert _auth_state(db) == before
    assert session_client.get("/trips").status_code == 200  # the logged-in user is still logged in


def test_merge_restore_leaves_users_and_sessions_untouched(client, seed, db):
    make_user(db, "anna")
    logged_in_client("anna", USER_PASSWORD)
    before = _auth_state(db)
    payload = client.get("/backup/export", params={"sections": ["customers"]}).json()
    for replace in ("true", "false"):
        r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": replace, "sections": ["customers"]})
        assert r.status_code == 200, r.text
        assert _auth_state(db) == before


def test_an_old_file_with_a_users_key_is_ignored(client, seed, db):
    make_user(db, "anna")
    before = _auth_state(db)
    payload = _full_payload(client, seed, db)
    payload["users"] = [{"id": 99, "name": "intruder", "password_hash": "scrypt$x", "role": "admin"}]
    payload["sessions"] = [{"token_hash": "a" * 64, "user_id": 99}]
    payload["meta"]["sections"] = ALL_SECTIONS + ["users", "sessions"]
    r = client.post("/backup/import", files=backup_file(payload), data={"replace_existing": "true", "sections": ALL_SECTIONS + ["users", "sessions"]})
    assert r.status_code == 200, r.text
    assert _auth_state(db) == before
    assert "users" not in r.json().get("sections_applied", [])


def test_a_file_that_only_has_users_is_refused(client, seed, db):
    make_user(db, "anna")
    before = _auth_state(db)
    r = client.post("/backup/import", files=backup_file({"app": "x", "users": [{"name": "intruder"}]}), data={"replace_existing": "true", "sections": ["users"]})
    assert r.status_code == 400
    assert _auth_state(db) == before
    assert db.execute(select(models.User).where(models.User.name == "intruder")).first() is None
