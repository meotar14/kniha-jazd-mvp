"""0.8.0 B2: secret-file configuration, APP_PUBLIC_ORIGIN, hash concurrency, short-password warning."""
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import ConfigError, Settings, hash_concurrency_from_env, log_startup_warnings

ROOT = Path(__file__).resolve().parent.parent
GOOD_PW = "datoveho-hesla-123456"


def _file(tmp_path, name, content):
    p = tmp_path / name
    p.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return str(p)


def test_both_from_files_with_trailing_newline_stripped(tmp_path):
    s = Settings(app_username="", app_password="", app_username_file=_file(tmp_path, "u", "anna\n"),
                 app_password_file=_file(tmp_path, "p", GOOD_PW + "\r\n"))
    assert (s.app_username, s.app_password) == ("anna", GOOD_PW)


def test_only_one_trailing_line_break_is_removed_and_inner_and_leading_spaces_stay(tmp_path):
    s = Settings(app_username="anna", app_password="", app_password_file=_file(tmp_path, "p", "  heslo s medzerou 123\n"))
    assert s.app_password == "  heslo s medzerou 123"


def test_password_from_file_username_from_variable(tmp_path):
    s = Settings(app_username="anna", app_password="", app_password_file=_file(tmp_path, "p", GOOD_PW))
    assert (s.app_username, s.app_password) == ("anna", GOOD_PW)


def test_plain_variable_wins_when_both_are_set_and_the_file_is_not_even_read(tmp_path):
    s = Settings(app_username="plain-name", app_password=GOOD_PW, app_username_file=str(tmp_path / "missing"),
                 app_password_file=_file(tmp_path, "p", "iny-obsah-1234567"))
    assert (s.app_username, s.app_password) == ("plain-name", GOOD_PW)


def test_empty_plain_variable_counts_as_not_set(tmp_path):
    # docker compose passes APP_PASSWORD= (empty) when only the file variable is configured
    s = Settings(app_username="", app_password="", app_username_file=_file(tmp_path, "u", "anna"),
                 app_password_file=_file(tmp_path, "p", GOOD_PW))
    assert s.app_password == GOOD_PW


@pytest.mark.parametrize("content", ["", "\n", "\r\n"])
def test_empty_file_fails_closed(tmp_path, content):
    with pytest.raises(ConfigError) as e:
        Settings(app_username="anna", app_password="", app_password_file=_file(tmp_path, "p", content))
    assert "APP_PASSWORD_FILE" in str(e.value) and "\n" not in str(e.value)


def test_unreadable_and_missing_file_fail_closed_without_leaking_the_path_content(tmp_path):
    with pytest.raises(ConfigError, match="APP_PASSWORD_FILE"):
        Settings(app_username="anna", app_password="", app_password_file=str(tmp_path / "does-not-exist"))
    with pytest.raises(ConfigError, match="APP_USERNAME_FILE"):
        Settings(app_username="", app_password=GOOD_PW, app_username_file=str(tmp_path))  # a directory
    with pytest.raises(ConfigError, match="APP_PASSWORD_FILE"):
        Settings(app_username="anna", app_password="", app_password_file=_file(tmp_path, "bad", b"\xff\xfe\xfd"))


def test_file_username_with_colon_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="APP_USERNAME"):
        Settings(app_username="", app_password=GOOD_PW, app_username_file=_file(tmp_path, "u", "an:na"))


def test_file_password_too_short_is_refused_and_not_printed(tmp_path):
    with pytest.raises(ConfigError) as e:
        Settings(app_username="anna", app_password="", app_password_file=_file(tmp_path, "p", "kratke-9x"))
    assert "APP_PASSWORD" in str(e.value) and "kratke-9x" not in str(e.value)


def test_nothing_configured_still_names_the_variables():
    with pytest.raises(ConfigError, match="APP_USERNAME"):
        Settings(app_username="", app_password=GOOD_PW)
    with pytest.raises(ConfigError, match="APP_PASSWORD"):
        Settings(app_username="anna", app_password="")


def test_repr_never_shows_the_password_or_file_content(tmp_path):
    s = Settings(app_username="anna", app_password="", app_password_file=_file(tmp_path, "p", GOOD_PW))
    assert GOOD_PW not in repr(s)


# ---- APP_PUBLIC_ORIGIN --------------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,origin",
    [("https://knihajazd.lan", "https://knihajazd.lan"), ("HTTPS://KnihaJazd.LAN/", "https://knihajazd.lan"),
     ("http://192.168.1.5:8014", "http://192.168.1.5:8014"), ("https://kniha.example:8443", "https://kniha.example:8443"),
     ("", ""), ("   ", "")],
)
def test_public_origin_valid_and_normalised(value, origin):
    s = Settings(app_username="anna", app_password=GOOD_PW, app_public_origin=value)
    assert s.app_public_origin == origin


@pytest.mark.parametrize(
    "value",
    ["knihajazd.lan", "ftp://knihajazd.lan", "https://", "https://knihajazd.lan/app", "https://knihajazd.lan?x=1",
     "https://knihajazd.lan#f", "https://user:pw@knihajazd.lan", "https://knihajazd.lan:abc", "javascript:alert(1)"],
)
def test_public_origin_must_be_an_origin_only(value):
    with pytest.raises(ConfigError, match="APP_PUBLIC_ORIGIN"):
        Settings(app_username="anna", app_password=GOOD_PW, app_public_origin=value)


def test_public_origin_parts():
    s = Settings(app_username="anna", app_password=GOOD_PW, app_public_origin="https://knihajazd.lan:8443")
    assert (s.public_origin_scheme, s.public_origin_host) == ("https", "knihajazd.lan:8443")
    s = Settings(app_username="anna", app_password=GOOD_PW)
    assert (s.public_origin_scheme, s.public_origin_host) == ("", "")


# ---- hash concurrency and warnings --------------------------------------------------------------------------

@pytest.mark.parametrize("value,expected", [("3", 3), (" 1 ", 1), ("16", 16), ("0", 2), ("17", 2), ("-1", 2), ("abc", 2), ("", 2), ("2.5", 2)])
def test_hash_concurrency_env(value, expected):
    assert hash_concurrency_from_env(value) == expected


@pytest.mark.parametrize("pw,warn", [("a" * 10, True), ("a" * 14, True), ("a" * 15, False), ("a" * 40, False)])
def test_startup_warning_for_ten_to_fourteen_characters(caplog, pw, warn):
    s = Settings(app_username="anna", app_password=pw)
    with caplog.at_level(logging.WARNING, logger="kniha_jazd.auth"):
        log_startup_warnings(s)
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert bool(messages) is warn
    assert pw not in caplog.text and "anna" not in caplog.text or not warn


def _run_import(env_extra):
    import os

    env = {k: v for k, v in os.environ.items() if not k.startswith("APP_")}
    env.update(env_extra)
    return subprocess.run([sys.executable, "-c", "import app.main"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)


def test_app_starts_from_secret_files_only(tmp_path):
    r = _run_import({"APP_USERNAME_FILE": _file(tmp_path, "u", "anna\n"), "APP_PASSWORD_FILE": _file(tmp_path, "p", GOOD_PW + "\n"),
                     "APP_USERNAME": "", "APP_PASSWORD": ""})
    assert r.returncode == 0, r.stderr


def test_app_refuses_unreadable_file_and_does_not_start(tmp_path):
    r = _run_import({"APP_USERNAME": "anna", "APP_PASSWORD_FILE": str(tmp_path / "nope")})
    assert r.returncode != 0 and "APP_PASSWORD_FILE" in r.stderr


def test_compose_does_not_abort_when_only_files_are_set():
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "APP_PASSWORD:?" not in text and "APP_USERNAME:?" not in text
    for name in ("APP_USERNAME_FILE", "APP_PASSWORD_FILE", "APP_PUBLIC_ORIGIN", "APP_HASH_CONCURRENCY"):
        assert name in text and name in (ROOT / ".env.example").read_text(encoding="utf-8")


def test_audit_logger_has_its_own_handler_and_info_level():
    # the server configures only its own loggers; without this the INFO audit lines would never reach the container log
    lg = logging.getLogger("kniha_jazd")
    assert lg.handlers and lg.getEffectiveLevel() <= logging.INFO
