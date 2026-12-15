from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


POSTGRES_CONNECT_TIMEOUT_SECONDS = 10


def engine_kwargs(url: str) -> dict:
    """Keyword arguments for create_engine. PostgreSQL: a connect timeout, so a server that accepts the TCP connection
    but never answers cannot hold requests for the OS default (about 30 s); other databases keep their own defaults."""
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("postgresql"):
        kwargs["connect_args"] = {"connect_timeout": POSTGRES_CONNECT_TIMEOUT_SECONDS}
    return kwargs


engine = create_engine(settings.database_url, **engine_kwargs(settings.database_url))
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
