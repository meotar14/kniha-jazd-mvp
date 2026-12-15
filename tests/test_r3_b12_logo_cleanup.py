"""0.8.0 round 3, B12: a failing cleanup of old logo files never fails a saved logo upload."""
import logging
from pathlib import Path

from app import main

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_unlink_failure_is_logged_and_the_upload_succeeds(client, seed, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(main, "UPLOADS_DIR", tmp_path)
    (tmp_path / "company_logo.jpg").write_bytes(b"old")

    def _boom(self, missing_ok=False):
        raise PermissionError("read-only")

    monkeypatch.setattr(Path, "unlink", _boom)
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.logo"):
        r = client.post("/settings/logo", files={"file": ("l.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["company_logo_url"] == "/assets/company_logo.png"
    assert (tmp_path / "company_logo.png").read_bytes() == PNG
    assert "company_logo.jpg" in caplog.text
