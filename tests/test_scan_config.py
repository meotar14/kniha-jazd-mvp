"""0.9.0 R1: receipt-scan configuration (invented key values only)."""
import dataclasses

import pytest

from app.config import ConfigError, Settings

KEY = "test-key-0123456789abcdef"


def _s(**kw):
    return Settings(**kw)


def _file(tmp_path, content, name="k"):
    p = tmp_path / name
    p.write_bytes(content.encode() if isinstance(content, str) else content)
    return str(p)


def test_defaults_everything_off_and_models_are_dated_ids():
    s = _s()
    assert s.mistral_api_key == "" and s.scan_enabled is False
    assert s.scan_ocr_model == "mistral-ocr-4-1" and s.scan_extract_model == "mistral-small-2603"
    assert s.scan_max_bytes == 8388608 and s.mistral_region == "global"
    assert s.mistral_host == "api.mistral.ai" and s.mistral_base_url == "https://api.mistral.ai"


@pytest.mark.parametrize("key,zdr,expected", [
    ("", "", False), ("", "1", False), (KEY, "", False), (KEY, "0", False), (KEY, "true", False), (KEY, "yes", False),
    (KEY, "01", False), (KEY, "2", False), (KEY, "1", True), (KEY, " 1 ", True),
])
def test_scan_enabled_needs_key_and_exactly_one(key, zdr, expected):
    assert _s(mistral_api_key=key, scan_zdr_confirmed=zdr).scan_enabled is expected


def test_key_from_file_trailing_newline_stripped(tmp_path):
    s = _s(mistral_api_key_file=_file(tmp_path, KEY + "\n"), scan_zdr_confirmed="1")
    assert s.mistral_api_key == KEY and s.scan_enabled


def test_both_key_and_file_set_fails_closed_without_value(tmp_path):
    with pytest.raises(ConfigError) as e:
        _s(mistral_api_key=KEY, mistral_api_key_file=_file(tmp_path, KEY))
    assert "MISTRAL_API_KEY" in str(e.value) and KEY not in str(e.value)


def test_empty_strings_count_as_not_set_compose_passes_them(tmp_path):
    s = _s(mistral_api_key="", mistral_api_key_file="", scan_zdr_confirmed="", mistral_region="", scan_ocr_model="",
           scan_extract_model="", scan_max_bytes="")
    assert not s.scan_enabled and s.mistral_region == "global" and s.scan_max_bytes == 8388608
    s = _s(mistral_api_key="", mistral_api_key_file=_file(tmp_path, KEY))   # one of the two empty is fine
    assert s.mistral_api_key == KEY


@pytest.mark.parametrize("content", ["", "\n", b"\xff\xfe"])
def test_bad_key_file_fails_closed(tmp_path, content):
    with pytest.raises(ConfigError):
        _s(mistral_api_key_file=_file(tmp_path, content))


def test_missing_key_file_fails_closed(tmp_path):
    with pytest.raises(ConfigError) as e:
        _s(mistral_api_key_file=str(tmp_path / "nope"))
    assert str(tmp_path) not in str(e.value)


@pytest.mark.parametrize("bad", ["short", "has space in it 123", "tab\tkey-0123456789", "kľúč-0123456789ab", "a" * 300,
                                 "key-with-newline\nX-Evil: 1", "ctrl\x01key-0123456789"])
def test_key_shape_is_validated_and_never_echoed(bad):
    with pytest.raises(ConfigError) as e:
        _s(mistral_api_key=bad)
    assert bad.strip() not in str(e.value)


@pytest.mark.parametrize("region,host", [("global", "api.mistral.ai"), ("eu", "api.eu.mistral.ai"), ("EU", "api.eu.mistral.ai"),
                                         (" global ", "api.mistral.ai"), ("", "api.mistral.ai")])
def test_region_enum_maps_to_two_hosts_only(region, host):
    assert _s(mistral_region=region).mistral_host == host


@pytest.mark.parametrize("region", ["us", "https://evil.example", "api.mistral.ai", "eu2", "global/x", "0"])
def test_region_anything_else_fails_closed(region):
    with pytest.raises(ConfigError):
        _s(mistral_region=region)


def test_models_and_max_bytes_overrides_and_bad_values():
    s = _s(scan_ocr_model="mistral-ocr-9-9", scan_extract_model="mistral-small-2701", scan_max_bytes="1000000")
    assert (s.scan_ocr_model, s.scan_extract_model, s.scan_max_bytes) == ("mistral-ocr-9-9", "mistral-small-2701", 1000000)
    for bad in ("abc", "0", "-5", "999999999999", "16777217", "8 MB", "1.5"):      # round 2: fail closed, no silent default
        with pytest.raises(ConfigError) as e:
            _s(scan_max_bytes=bad)
        assert "SCAN_MAX_BYTES" in str(e.value) and bad not in str(e.value)
    assert _s(scan_max_bytes="16777216").scan_max_bytes == 16 * 1024 * 1024 and _s(scan_max_bytes="").scan_max_bytes == 8388608
    with pytest.raises(ConfigError):
        _s(scan_extract_model="x y")
    with pytest.raises(ConfigError):
        _s(scan_ocr_model="a/../b")


def test_key_never_in_repr_or_str_or_replace_error():
    s = _s(mistral_api_key=KEY, scan_zdr_confirmed="1")
    for text in (repr(s), str(s), f"{s}", repr(dataclasses.fields(s))):
        assert KEY not in text
    assert "mistral_api_key" not in repr(s)


def test_the_module_level_settings_has_the_scan_off_in_tests():
    from app import config
    assert config.settings.scan_enabled is False


def test_compose_passes_every_scan_variable_as_optional_and_env_example_documents_them():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    compose, example = (root / "docker-compose.yml").read_text(encoding="utf-8"), (root / ".env.example").read_text(encoding="utf-8")
    api_part = compose.split("  api:")[1]
    for name in ("MISTRAL_API_KEY", "MISTRAL_API_KEY_FILE", "SCAN_ZDR_CONFIRMED", "MISTRAL_REGION", "SCAN_OCR_MODEL",
                 "SCAN_EXTRACT_MODEL", "SCAN_MAX_BYTES"):
        assert f"{name}: ${{{name}:-}}" in api_part, name
        assert name in example
    assert "MISTRAL" not in compose.split("  api:")[0]
    # no real-looking value anywhere in the example (every scan line is a comment)
    assert not [l for l in example.splitlines() if l.startswith(("MISTRAL", "SCAN_"))]
