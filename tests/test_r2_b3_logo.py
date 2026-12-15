"""0.8.0 round 2, B3: logo size cap, old logo files removed, nosniff and an SVG sandbox on /assets/."""
import pytest

from app import main

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
JPG = b"\xff\xd8\xff\xe0" + b"0" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><script>alert(1)</script></svg>'


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOADS_DIR", tmp_path)
    return tmp_path


def _upload(client, name: str, data: bytes, ctype: str = "application/octet-stream"):
    return client.post("/settings/logo", files={"file": (name, data, ctype)})


def test_logo_over_2_mb_is_refused_and_nothing_is_stored(client, seed, uploads):
    r = _upload(client, "logo.png", b"0" * (2 * 1024 * 1024 + 1))
    assert r.status_code == 413
    assert r.json()["detail"] == "Logo je príliš veľké (najviac 2 MB)."
    assert list(uploads.iterdir()) == []


def test_logo_of_exactly_2_mb_is_accepted(client, seed, uploads):
    assert _upload(client, "logo.png", b"0" * (2 * 1024 * 1024)).status_code == 200


def test_new_logo_removes_older_ones_with_other_extensions(client, seed, uploads):
    (uploads / "company_logo.svg").write_bytes(SVG)
    (uploads / "company_logo.jpg").write_bytes(JPG)
    (uploads / "other.txt").write_text("keep")
    r = _upload(client, "x.PNG", PNG)
    assert r.status_code == 200
    assert sorted(p.name for p in uploads.iterdir()) == ["company_logo.png", "other.txt"]
    assert r.json()["company_logo_url"] == "/assets/company_logo.png"


def test_same_extension_is_overwritten_not_deleted(client, seed, uploads):
    _upload(client, "a.png", PNG)
    _upload(client, "b.png", PNG + b"1")
    assert (uploads / "company_logo.png").read_bytes() == PNG + b"1"


@pytest.mark.parametrize("name,data,ctype", [("l.png", PNG, "image/png"), ("l.jpg", JPG, "image/jpeg"), ("l.svg", SVG, "image/svg+xml")])
def test_page_still_gets_the_logo_back_for_png_jpg_svg(client, seed, uploads, name, data, ctype):
    url = _upload(client, name, data, ctype).json()["company_logo_url"]
    assert client.get("/settings").json()["company_logo_url"] == url
    r = client.get(url)
    assert r.status_code == 200 and r.content == data
    assert r.headers["content-type"].startswith(ctype)
    assert r.headers["x-content-type-options"] == "nosniff"


def test_svg_gets_a_sandbox_policy_png_does_not(client, seed, uploads):
    svg = client.get(_upload(client, "l.svg", SVG).json()["company_logo_url"])
    assert svg.headers["content-security-policy"] == "sandbox; default-src 'none'; style-src 'unsafe-inline'"
    png = client.get(_upload(client, "l.png", PNG).json()["company_logo_url"])
    assert "content-security-policy" not in png.headers
    assert not (uploads / "company_logo.svg").exists()


def test_branding_files_get_nosniff_too(client):
    r = client.get("/assets/airo_default_logo.png")
    assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff"
