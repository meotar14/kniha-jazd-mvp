"""0.8.0 round 3b, T2: the log line of a failed backup import carries no row values (personal data)."""
import json
import logging

from sqlalchemy.exc import IntegrityError

from app import main


def test_failed_import_log_has_no_parameters_and_no_traceback_at_warning(client, db, seed, monkeypatch, caplog):
    backup = json.loads(client.get("/backup/export").text)
    secret = "Tajny Zakaznik Novak s.r.o."

    def boom(*args, **kwargs):
        raise IntegrityError("INSERT INTO customers (name) VALUES (?)", {"name": secret}, Exception("UNIQUE constraint failed: customers.name"))

    monkeypatch.setattr(main, "_full_restore_backup", boom)
    monkeypatch.setattr(main, "_merge_backup_sections", boom)
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.backup"):
        res = client.post("/backup/import", files={"file": ("b.json", json.dumps(backup).encode(), "application/json")}, data={"replace_existing": "false"})
    assert res.status_code == 400
    text = caplog.text
    assert "IntegrityError" in text and "UNIQUE constraint failed" in text
    assert secret not in text and "parameters" not in text and "Traceback" not in text
    assert all(not record.exc_info for record in caplog.records if record.name == "kniha_jazd.backup")


def test_log_line_is_one_line_cut_at_300_characters(client, db, seed, monkeypatch, caplog):
    backup = json.loads(client.get("/backup/export").text)
    monkeypatch.setattr(main, "_merge_backup_sections", lambda *a, **k: (_ for _ in ()).throw(ValueError("x" * 1000 + "\nsecond line")))
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.backup"):
        client.post("/backup/import", files={"file": ("b.json", json.dumps(backup).encode(), "application/json")}, data={"replace_existing": "false"})
    message = [r.getMessage() for r in caplog.records if r.name == "kniha_jazd.backup"][0]
    assert "second line" not in message and message.count("x") == 300


def test_traceback_only_at_debug(client, db, seed, monkeypatch, caplog):
    backup = json.loads(client.get("/backup/export").text)
    monkeypatch.setattr(main, "_merge_backup_sections", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad")))
    with caplog.at_level(logging.DEBUG, logger="kniha_jazd.backup"):
        client.post("/backup/import", files={"file": ("b.json", json.dumps(backup).encode(), "application/json")}, data={"replace_existing": "false"})
    assert any(r.exc_info for r in caplog.records if r.name == "kniha_jazd.backup")
