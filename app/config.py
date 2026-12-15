from dataclasses import dataclass, field
import os

MIN_PASSWORD_LENGTH = 10
DEFAULT_HASH_CONCURRENCY = 2


def hash_concurrency_from_env(value: str | None = None) -> int:
    """APP_HASH_CONCURRENCY: how many password hashes may run at once (1-16, default 2); anything else = default."""
    raw = os.getenv("APP_HASH_CONCURRENCY", "") if value is None else value
    try:
        number = int(raw.strip())
    except ValueError:
        return DEFAULT_HASH_CONCURRENCY
    return number if 1 <= number <= 16 else DEFAULT_HASH_CONCURRENCY


class ConfigError(RuntimeError):
    """The configuration is unusable; the application refuses to start."""


@dataclass(frozen=True)
class Settings:
    postgres_db: str = os.getenv("POSTGRES_DB", "kniha_jazd")
    postgres_user: str = os.getenv("POSTGRES_USER", "kniha_user")
    postgres_password: str = os.getenv("POSTGRES_PASSWORD", "kniha_pass")
    postgres_host: str = os.getenv("POSTGRES_HOST", "localhost")
    postgres_port: str = os.getenv("POSTGRES_PORT", "5432")

    # Login: one name and password for the whole application. Required, no default, no "disabled" mode.
    app_username: str = os.getenv("APP_USERNAME", "")
    app_password: str = field(default=os.getenv("APP_PASSWORD", ""), repr=False)

    def __post_init__(self) -> None:
        if not self.app_username.strip():
            raise ConfigError("Aplikácia sa nespustí: premenná APP_USERNAME musí byť nastavená a nesmie byť prázdna.")
        if ":" in self.app_username:
            raise ConfigError("Aplikácia sa nespustí: premenná APP_USERNAME nesmie obsahovať dvojbodku.")
        if not self.app_password:
            raise ConfigError("Aplikácia sa nespustí: premenná APP_PASSWORD musí byť nastavená a nesmie byť prázdna.")
        if len(self.app_password.strip()) < MIN_PASSWORD_LENGTH:
            raise ConfigError(
                f"Aplikácia sa nespustí: premenná APP_PASSWORD musí mať aspoň {MIN_PASSWORD_LENGTH} znakov. Medzery na začiatku a na konci sa nepočítajú."
            )

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
