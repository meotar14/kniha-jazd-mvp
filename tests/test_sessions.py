"""0.8.0 B3: server-side sessions (hashed tokens, idle + absolute expiry, per-request role read, bounded cleanup)."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app import models, sessions
from auth_helpers import make_user

T0 = datetime(2026, 12, 1, 12, 0, 0)


@pytest.fixture
def clock(monkeypatch):
    state = {"now": T0}
    monkeypatch.setattr(sessions, "now", lambda: state["now"])

    def advance(**kw):
        state["now"] = state["now"] + timedelta(**kw)

    state["advance"] = advance
    return state


def _count(db, **where):
    db.expire_all()
    return len(db.execute(select(models.AuthSession).filter_by(**where)).scalars().all())


def test_token_is_random_and_only_its_sha256_is_stored(db, clock):
    u = make_user(db)
    t1, t2 = sessions.create_session(db, u.id), sessions.create_session(db, u.id)
    assert t1 != t2 and len(t1) >= 43
    stored = {r.token_hash for r in db.execute(select(models.AuthSession)).scalars()}
    assert stored == {sessions.hash_token(t1), sessions.hash_token(t2)}
    assert t1 not in stored and all(len(h) == 64 for h in stored)


def test_session_table_has_no_password_fingerprint_column():
    assert {c.name for c in models.AuthSession.__table__.columns} == {"id", "token_hash", "user_id", "created_at", "last_seen_at", "expires_at"}


def test_lookup_returns_the_user_context(db, session_factory, clock):
    u = make_user(db, "anna", "admin", display_name="Anna K.")
    token = sessions.create_session(db, u.id)
    ctx = sessions.lookup(session_factory, token)
    assert (ctx.name, ctx.display_name, ctx.role, ctx.emergency, ctx.must_change_password) == ("anna", "Anna K.", "admin", False, False)
    assert sessions.lookup(session_factory, "nope") is None and sessions.lookup(session_factory, "") is None


def test_emergency_session_context(db, session_factory, clock):
    token = sessions.create_session(db, None)
    ctx = sessions.lookup(session_factory, token)
    assert ctx.emergency is True and ctx.role == "admin" and ctx.must_change_password is False and ctx.user_id is None
    from app.config import settings

    assert ctx.name == ctx.display_name == settings.app_username


def test_idle_expiry_seven_days_from_last_seen(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    clock["advance"](days=6, hours=23)
    assert sessions.lookup(session_factory, token) is not None  # touches last_seen_at
    clock["advance"](days=6, hours=23)
    assert sessions.lookup(session_factory, token) is not None
    clock["advance"](days=7)
    assert sessions.lookup(session_factory, token) is None
    assert _count(db) == 0  # the dead row is removed


def test_absolute_expiry_thirty_days_even_when_active(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    for _ in range(29):  # active every day
        clock["advance"](days=1)
        assert sessions.lookup(session_factory, token) is not None
    clock["advance"](days=1)  # day 30 exactly
    assert sessions.lookup(session_factory, token) is None


def test_last_seen_written_at_most_once_a_minute(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    row = lambda: (db.expire_all(), db.execute(select(models.AuthSession)).scalar_one())[1]
    clock["advance"](seconds=30)
    sessions.lookup(session_factory, token)
    assert row().last_seen_at == T0
    clock["advance"](seconds=31)
    sessions.lookup(session_factory, token)
    assert row().last_seen_at == T0 + timedelta(seconds=61)


def test_disabled_user_loses_access_with_an_issued_cookie(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    assert sessions.lookup(session_factory, token) is not None
    u.is_active = False
    db.commit()
    assert sessions.lookup(session_factory, token) is None
    u.is_active = True
    db.commit()
    assert sessions.lookup(session_factory, token) is not None  # nothing was stored on the session


def test_demoted_user_is_user_at_the_next_request(db, session_factory, clock):
    u = make_user(db, "boss", "admin")
    token = sessions.create_session(db, u.id)
    assert sessions.lookup(session_factory, token).role == "admin"
    u.role = "user"
    db.commit()
    assert sessions.lookup(session_factory, token).role == "user"


def test_must_change_flag_is_read_each_time(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    assert sessions.lookup(session_factory, token).must_change_password is False
    u.must_change_password = True
    db.commit()
    assert sessions.lookup(session_factory, token).must_change_password is True


def test_deleted_user_loses_access_even_with_foreign_keys_off(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    db.delete(u)
    db.commit()
    assert sessions.lookup(session_factory, token) is None  # orphan row: no reliance on cascades


def test_password_reset_helpers_delete_that_users_sessions_explicitly(db, session_factory, clock):
    a, b = make_user(db, "anna"), make_user(db, "boris")
    ta1, ta2, tb = sessions.create_session(db, a.id), sessions.create_session(db, a.id), sessions.create_session(db, b.id)
    sessions.delete_user_sessions(db, a.id, keep_token=ta1)
    assert sessions.lookup(session_factory, ta1) is not None and sessions.lookup(session_factory, ta2) is None
    assert sessions.lookup(session_factory, tb) is not None
    sessions.delete_user_sessions(db, a.id)
    assert sessions.lookup(session_factory, ta1) is None


def test_delete_session_by_token(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    sessions.delete_session(db, token)
    sessions.delete_session(db, "unknown-token")  # harmless
    assert sessions.lookup(session_factory, token) is None


def test_startup_deletes_every_emergency_session_and_keeps_user_sessions(db, session_factory, clock):
    u = make_user(db)
    sessions.create_session(db, None)
    sessions.create_session(db, None)
    keep = sessions.create_session(db, u.id)
    sessions.startup_cleanup(session_factory)
    assert _count(db, user_id=None) == 0 and sessions.lookup(session_factory, keep) is not None


def test_cleanup_is_bounded_per_run(db, clock):
    u = make_user(db)
    for i in range(700):
        db.add(models.AuthSession(token_hash=f"{i:064d}", user_id=u.id, created_at=T0 - timedelta(days=40),
                                  last_seen_at=T0 - timedelta(days=40), expires_at=T0 - timedelta(days=10)))
    live = sessions.create_session(db, u.id)
    db.commit()
    assert sessions.cleanup_expired(db, limit=300) == 300
    assert _count(db) == 700 - 300 + 1
    assert sessions.cleanup_expired(db) == sessions.CLEANUP_BATCH == 300
    assert sessions.cleanup_expired(db) == 100
    assert _count(db) == 1 and live


def test_idle_rows_are_cleaned_too(db, clock):
    u = make_user(db)
    sessions.create_session(db, u.id)
    clock["advance"](days=8)
    assert sessions.cleanup_expired(db) == 1


def test_lookup_closes_its_db_session_before_returning(db, session_factory, clock):
    u = make_user(db)
    token = sessions.create_session(db, u.id)
    opened = []

    def factory():
        s = session_factory()
        opened.append(s)
        return s

    sessions.lookup(factory, token)
    assert opened and all(s.in_transaction() is False for s in opened)


def test_database_error_propagates_to_the_caller(clock):
    def broken():
        raise OperationalError("select", {}, Exception("db down"))

    with pytest.raises(OperationalError):
        sessions.lookup(broken, "token")
