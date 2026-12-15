"""0.8.0 round 2, B5: PostgreSQL gets a connect timeout, SQLite is left alone."""
from app import db


def test_postgres_url_gets_a_connect_timeout_and_keeps_pre_ping():
    kwargs = db.engine_kwargs("postgresql+psycopg2://u:p@h:5432/d")
    assert kwargs == {"pool_pre_ping": True, "connect_args": {"connect_timeout": 10}}


def test_sqlite_url_gets_no_connect_args():
    assert db.engine_kwargs("sqlite://") == {"pool_pre_ping": True}
