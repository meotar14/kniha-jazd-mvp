from app.config import settings
from app.db import engine


def test_real_database_is_unreachable_by_design():
    assert settings.postgres_host.endswith(".invalid")
    assert ".invalid" in str(engine.url)


def test_client_runs_on_sqlite_without_startup_events(client, seed):
    # No startup/migration events ran (they would hit the unreachable PostgreSQL host); schema comes from create_all in the fixture.
    r = client.get("/vehicles")
    assert r.status_code == 200
    assert [v["plate_number"] for v in r.json()] == ["TEST-001"]


def test_foreign_keys_pragma_matches_mode(db, fk_mode):
    value = db.execute(__import__("sqlalchemy").text("PRAGMA foreign_keys")).scalar()
    assert value == (1 if fk_mode == "fk_on" else 0)
