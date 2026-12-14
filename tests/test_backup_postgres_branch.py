"""The PostgreSQL-only branch of the backup engine, run against a fake session (no database).

SQLite never takes this branch, so a missing import or name in the moved code would stay invisible to the rest of the suite.
"""
from types import SimpleNamespace

from app import backup


class FakeSession:
    def __init__(self, dialect_name):
        self._bind = SimpleNamespace(dialect=SimpleNamespace(name=dialect_name))
        self.executed = []

    def get_bind(self):
        return self._bind

    def execute(self, statement, *args, **kwargs):
        self.executed.append(str(statement))


def test_reset_postgres_sequences_runs_one_setval_per_table_on_postgresql_only():
    session = FakeSession("postgresql")
    backup._reset_postgres_sequences(session)
    tables = ["vehicles", "drivers", "customers", "month_plans", "trips", "refuels", "holidays"]
    assert len(session.executed) == len(tables)
    for table, sql in zip(tables, session.executed):
        assert "setval" in sql and f"pg_get_serial_sequence('{table}', 'id')" in sql and f"FROM {table}" in sql

    other = FakeSession("sqlite")
    backup._reset_postgres_sequences(other)
    assert other.executed == []
