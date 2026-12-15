"""0.8.0 round 3, B13: a file name too long for the file system (or with a NUL byte) is a 404 on /assets/, never a 500."""
import pytest

from tests.test_r2_b2_assets_paths import _raw_get


@pytest.mark.parametrize("name", ["a" * 255, "a" * 256, "a" * 5000, "a" * 5000 + ".png", "x%00y", "%00"])
def test_long_and_nul_names_answer_404(client, name):
    status, body = _raw_get(f"/assets/{name}")
    assert status == 404, (name[:20], status)
    assert "Súbor sa nenašiel".encode() in body
