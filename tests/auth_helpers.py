"""Helpers for the 0.8.0 auth tests: invented users with a cheap precomputed hash, cookie clients."""
from datetime import datetime

from fastapi.testclient import TestClient

from app import models, passwords

USER_PASSWORD = "Heslo-Pouzivatela-15"
ADMIN_PASSWORD = "Heslo-Spravcu-1234567"
_FAST = (2**10, 8, 1)
USER_HASH = passwords.hash_password_sync(USER_PASSWORD, *_FAST)
ADMIN_HASH = passwords.hash_password_sync(ADMIN_PASSWORD, *_FAST)


def make_user(db, name="anna", role="user", password=None, active=True, must_change=False, display_name=None):
    pw_hash = ADMIN_HASH if (password or "") == ADMIN_PASSWORD else (USER_HASH if password in (None, USER_PASSWORD) else passwords.hash_password_sync(password, *_FAST))
    user = models.User(
        name=name, name_key=name.casefold(), display_name=display_name or name, password_hash=pw_hash, role=role,
        is_active=active, must_change_password=must_change, created_at=datetime.utcnow(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def anon_client():
    """A client with NO default Basic header (the conftest shim only fills in when headers=None)."""
    from app.main import app

    return TestClient(app, headers={})


def login(client, name, password, **headers):
    return client.post("/auth/login", json={"name": name, "password": password}, headers=headers)


def logged_in_client(name, password):
    c = anon_client()
    r = login(c, name, password)
    assert r.status_code == 200, r.text
    return c
