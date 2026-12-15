"""0.8.0 round 3, B14: the uploaded logo is revalidated every time, other assets keep their defaults."""
from app import main

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_company_logo_answers_no_cache_and_keeps_its_etag(client, seed, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOADS_DIR", tmp_path)
    url = client.post("/settings/logo", files={"file": ("l.png", PNG, "image/png")}).json()["company_logo_url"]
    r = client.get(url)
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers.get("etag") and r.headers.get("last-modified")


def test_a_replaced_logo_with_the_same_extension_is_served_anew(client, seed, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOADS_DIR", tmp_path)
    url = client.post("/settings/logo", files={"file": ("l.png", PNG, "image/png")}).json()["company_logo_url"]
    etag = client.get(url).headers["etag"]
    client.post("/settings/logo", files={"file": ("l.png", PNG + b"1234", "image/png")})
    r = client.get(url, headers={"If-None-Match": etag})
    assert r.status_code == 200 and r.content == PNG + b"1234"


def test_other_assets_have_no_cache_control(client):
    assert "cache-control" not in client.get("/assets/airo_default_logo.png").headers
