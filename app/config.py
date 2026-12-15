from dataclasses import dataclass, field
import logging
import os
import re
from urllib.parse import urlsplit

MIN_PASSWORD_LENGTH = 10
RECOMMENDED_PASSWORD_LENGTH = 15
DEFAULT_HASH_CONCURRENCY = 2


def hash_concurrency_from_env(value: str | None = None) -> int:
    """APP_HASH_CONCURRENCY: how many password hashes may run at once (1-16, default 2); anything else = default."""
    raw = os.getenv("APP_HASH_CONCURRENCY", "") if value is None else value
    try:
        number = int(raw.strip())
    except ValueError:
        return DEFAULT_HASH_CONCURRENCY
    return number if 1 <= number <= 16 else DEFAULT_HASH_CONCURRENCY


DEFAULT_OCR_MODEL = "mistral-ocr-4-1"
DEFAULT_EXTRACT_MODEL = "mistral-small-2603"
DEFAULT_SCAN_MAX_BYTES = 8 * 1024 * 1024
MAX_SCAN_MAX_BYTES = 16 * 1024 * 1024  # memory: about 4 copies of the body per running scan, two scans at once
MISTRAL_HOSTS = {"global": "api.mistral.ai", "eu": "api.eu.mistral.ai"}  # the ONLY two hosts the key can ever go to
_KEY_SHAPE = re.compile(r"[\x21-\x7e]{8,256}")  # printable ASCII, no whitespace: an illegal header value could be echoed by the HTTP stack
_MODEL_SHAPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


class ConfigError(RuntimeError):
    """The configuration is unusable; the application refuses to start."""


def _read_secret_file(path: str, variable: str) -> str:
    """The content of a Docker-secrets style file without the trailing line break; fails closed (Slovak message,
    never the path content or the secret)."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(65536).decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"Aplikácia sa nespustí: súbor z premennej {variable} sa nedá prečítať.") from exc
    value = raw.rstrip("\r\n")
    if not value:
        raise ConfigError(f"Aplikácia sa nespustí: súbor z premennej {variable} je prázdny.")
    return value


def _normalise_origin(value: str) -> str:
    """`scheme://host[:port]` in lower case; anything but a bare http(s) origin fails closed."""
    text = value.strip()
    if not text:
        return ""
    error = ConfigError("Aplikácia sa nespustí: premenná APP_PUBLIC_ORIGIN musí byť adresa tvaru https://nazov alebo http://nazov:port bez cesty.")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as exc:
        raise error from exc
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise error
    if parts.username is not None or parts.password is not None or parts.path not in ("", "/") or parts.query or parts.fragment or "#" in text or "?" in text:
        raise error
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    return f"{parts.scheme.lower()}://{host}" + (f":{port}" if port is not None else "")


@dataclass(frozen=True)
class Settings:
    postgres_db: str = os.getenv("POSTGRES_DB", "kniha_jazd")
    postgres_user: str = os.getenv("POSTGRES_USER", "kniha_user")
    postgres_password: str = os.getenv("POSTGRES_PASSWORD", "kniha_pass")
    postgres_host: str = os.getenv("POSTGRES_HOST", "localhost")
    postgres_port: str = os.getenv("POSTGRES_PORT", "5432")

    # Emergency account (permanent, always admin, never stored in the database). It is the weakest account: its name
    # is discoverable (it is listed in Nastavenia and is the first guess of anyone who knows the app), so the password
    # is its ONLY protection. Failed attempts share a global budget (1 per second, 30 per minute, see app/auth.py),
    # a correct password always passes and the account is never locked. Use a long random password (15+ characters;
    # 10-14 only gives a startup warning). One name and password from the environment or from secret files. Required, no default,
    # no "disabled" mode. The plain variable wins when both are set (an empty one counts as not set).
    app_username: str = os.getenv("APP_USERNAME", "")
    app_password: str = field(default=os.getenv("APP_PASSWORD", ""), repr=False)
    app_username_file: str = os.getenv("APP_USERNAME_FILE", "")
    app_password_file: str = field(default=os.getenv("APP_PASSWORD_FILE", ""), repr=False)
    # Optional, e.g. https://kniha.example : cookie Secure flag and full-origin comparison for that host.
    app_public_origin: str = os.getenv("APP_PUBLIC_ORIGIN", "")

    # Receipt scan (0.9.0). The key lives only here (repr=False: it must never reach a log, an answer or an error text).
    # MISTRAL_API_KEY or MISTRAL_API_KEY_FILE (both set = the application refuses to start). The scan is ON only when a
    # key is present AND SCAN_ZDR_CONFIRMED is exactly "1" (the owner's deliberate declaration that retention is off).
    # MISTRAL_REGION is an enum (global | eu): the code maps it to one of two fixed hosts, there is no free URL.
    # Empty strings count as "not set" (compose passes `${VAR:-}`).
    mistral_api_key: str = field(default=os.getenv("MISTRAL_API_KEY", ""), repr=False)
    mistral_api_key_file: str = field(default=os.getenv("MISTRAL_API_KEY_FILE", ""), repr=False)
    scan_zdr_confirmed: str = os.getenv("SCAN_ZDR_CONFIRMED", "")
    mistral_region: str = os.getenv("MISTRAL_REGION", "")
    scan_ocr_model: str = os.getenv("SCAN_OCR_MODEL", "")
    scan_extract_model: str = os.getenv("SCAN_EXTRACT_MODEL", "")
    scan_max_bytes: int | str = os.getenv("SCAN_MAX_BYTES", "")

    def __post_init__(self) -> None:
        username, password = self.app_username, self.app_password
        if not username and self.app_username_file.strip():
            username = _read_secret_file(self.app_username_file.strip(), "APP_USERNAME_FILE")
        if not password and self.app_password_file.strip():
            password = _read_secret_file(self.app_password_file.strip(), "APP_PASSWORD_FILE")
        username = username.strip()  # once, here: the login form and Basic must compare the same name
        object.__setattr__(self, "app_username", username)
        object.__setattr__(self, "app_password", password)
        object.__setattr__(self, "app_public_origin", _normalise_origin(self.app_public_origin))
        self._init_scan()
        if not self.app_username.strip():
            raise ConfigError("Aplikácia sa nespustí: premenná APP_USERNAME (alebo APP_USERNAME_FILE) musí byť nastavená a nesmie byť prázdna.")
        if ":" in self.app_username:
            raise ConfigError("Aplikácia sa nespustí: premenná APP_USERNAME nesmie obsahovať dvojbodku.")
        if not self.app_password:
            raise ConfigError("Aplikácia sa nespustí: premenná APP_PASSWORD (alebo APP_PASSWORD_FILE) musí byť nastavená a nesmie byť prázdna.")
        if len(self.app_password.strip()) < MIN_PASSWORD_LENGTH:
            raise ConfigError(
                f"Aplikácia sa nespustí: premenná APP_PASSWORD musí mať aspoň {MIN_PASSWORD_LENGTH} znakov. Medzery na začiatku a na konci sa nepočítajú."
            )

    def _init_scan(self) -> None:
        """Normalise the scan settings; every error message names the variable only, never a value."""
        key, key_file = (self.mistral_api_key or "").strip(), (self.mistral_api_key_file or "").strip()
        if key and key_file:
            raise ConfigError("Aplikácia sa nespustí: nastav len jednu z premenných MISTRAL_API_KEY a MISTRAL_API_KEY_FILE, nie obe.")
        if not key and key_file:
            key = _read_secret_file(key_file, "MISTRAL_API_KEY_FILE").strip()
        if key and not _KEY_SHAPE.fullmatch(key):
            raise ConfigError("Aplikácia sa nespustí: kľúč v MISTRAL_API_KEY (alebo MISTRAL_API_KEY_FILE) má neplatný tvar.")
        region = (self.mistral_region or "global").strip().lower()
        if region not in MISTRAL_HOSTS:
            raise ConfigError("Aplikácia sa nespustí: premenná MISTRAL_REGION môže byť len global alebo eu.")
        models = []
        for variable, value, default in (("SCAN_OCR_MODEL", self.scan_ocr_model, DEFAULT_OCR_MODEL),
                                         ("SCAN_EXTRACT_MODEL", self.scan_extract_model, DEFAULT_EXTRACT_MODEL)):
            value = (value or "").strip() or default
            if not _MODEL_SHAPE.fullmatch(value):
                raise ConfigError(f"Aplikácia sa nespustí: premenná {variable} má neplatný tvar.")
            models.append(value)
        raw_max = str(self.scan_max_bytes if self.scan_max_bytes is not None else "").strip()
        try:
            max_bytes = int(raw_max) if raw_max else DEFAULT_SCAN_MAX_BYTES
        except ValueError:
            max_bytes = 0
        if not 1 <= max_bytes <= MAX_SCAN_MAX_BYTES:
            raise ConfigError("Aplikácia sa nespustí: premenná SCAN_MAX_BYTES musí byť celé číslo od 1 do 16777216 (16 MB).")
        for name, value in (("mistral_api_key", key), ("mistral_api_key_file", key_file), ("scan_zdr_confirmed", (self.scan_zdr_confirmed or "").strip()),
                            ("mistral_region", region), ("scan_ocr_model", models[0]), ("scan_extract_model", models[1]),
                            ("scan_max_bytes", max_bytes)):
            object.__setattr__(self, name, value)

    @property
    def scan_enabled(self) -> bool:
        return bool(self.mistral_api_key) and self.scan_zdr_confirmed == "1"

    @property
    def mistral_host(self) -> str:
        return MISTRAL_HOSTS[self.mistral_region]

    @property
    def mistral_base_url(self) -> str:
        return "https://" + self.mistral_host

    @property
    def public_origin_scheme(self) -> str:
        return self.app_public_origin.partition("://")[0]

    @property
    def public_origin_host(self) -> str:
        return self.app_public_origin.partition("://")[2]

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()

_log = logging.getLogger("kniha_jazd.auth")


def configure_logging() -> None:
    """The auth/audit lines (INFO, no secrets) must reach the container log: the server configures only its own
    loggers, so the application's `kniha_jazd` logger gets its own stderr handler once."""
    root = logging.getLogger("kniha_jazd")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        root.addHandler(handler)
    if root.level == logging.NOTSET:
        root.setLevel(logging.INFO)


configure_logging()


def log_startup_warnings(current: Settings | None = None) -> None:
    """A WARNING (never the value) for an emergency password of 10-14 characters: still accepted so existing
    deployments keep starting (never an error: no crash loop), but shorter than the 15 required for web users."""
    current = settings if current is None else current
    if len(current.app_password.strip()) < RECOMMENDED_PASSWORD_LENGTH:
        _log.warning(
            "Núdzové heslo (APP_PASSWORD) má menej než %d znakov. Názov núdzového účtu sa dá zistiť (je v prihlasovacom "
            "okne a v nastaveniach) a heslo je jediná ochrana tohto správcovského účtu: predĺž ho. "
            "Nové heslá používateľov na webe musia mať aspoň %d znakov.",
            RECOMMENDED_PASSWORD_LENGTH, RECOMMENDED_PASSWORD_LENGTH,
        )
