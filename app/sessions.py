"""Server-side cookie sessions. The cookie holds a random token; the table holds only its SHA-256.

Role and is_active are read from `users` on EVERY lookup, so a demoted, disabled or deleted user loses access at
the next request. Expiry: idle 7 days (from last_seen_at) and absolute 30 days (from created_at), both checked
every time. Cleanup is bounded. Functions here are synchronous (the middleware runs `lookup` in a worker thread) and
the lookup closes its own DB session before returning.
"""
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from . import models
from .config import settings

IDLE_TIMEOUT = timedelta(days=7)
ABSOLUTE_LIFETIME = timedelta(days=30)
TOUCH_INTERVAL = timedelta(minutes=1)
CLEANUP_BATCH = 300
COOKIE_MAX_AGE_SECONDS = int(ABSOLUTE_LIFETIME.total_seconds())


def now() -> datetime:
    """UTC, naive (like the other columns). A function so the tests can move the clock."""
    return datetime.utcnow()


@dataclass(frozen=True)
class AuthContext:
    name: str
    display_name: str
    role: str
    emergency: bool
    must_change_password: bool
    user_id: int | None
    token_hash: str


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(db: Session, user_id: int | None) -> str:
    """A fresh token for the user (None = emergency account). Also removes a bounded batch of dead rows."""
    cleanup_expired(db)
    token = new_token()
    moment = now()
    db.add(models.AuthSession(
        token_hash=hash_token(token), user_id=user_id, created_at=moment, last_seen_at=moment,
        expires_at=moment + ABSOLUTE_LIFETIME,
    ))
    db.commit()
    return token


def emergency_context(token_hash: str) -> AuthContext:
    name = settings.app_username
    return AuthContext(name=name, display_name=name, role="admin", emergency=True, must_change_password=False,
                       user_id=None, token_hash=token_hash)


def lookup(factory: Callable[[], Session], token: str) -> AuthContext | None:
    """The context of a valid session or None. Database errors propagate (the caller answers 503, never access)."""
    if not token:
        return None
    digest = hash_token(token)
    db = factory()
    try:
        row = db.execute(select(models.AuthSession).where(models.AuthSession.token_hash == digest)).scalar_one_or_none()
        if row is None:
            return None
        moment = now()
        if row.expires_at <= moment or row.last_seen_at + IDLE_TIMEOUT <= moment:
            db.delete(row)
            db.commit()
            return None
        if row.user_id is None:
            context = emergency_context(digest)
        else:
            user = db.get(models.User, row.user_id)
            if user is None:
                db.delete(row)  # orphan (the user was removed)
                db.commit()
                return None
            if not user.is_active:
                return None
            context = AuthContext(
                name=user.name, display_name=user.display_name or user.name, role=user.role, emergency=False,
                must_change_password=bool(user.must_change_password), user_id=user.id, token_hash=digest,
            )
        if moment - row.last_seen_at >= TOUCH_INTERVAL:
            row.last_seen_at = moment
            db.commit()
        return context
    finally:
        db.close()


def delete_session(db: Session, token: str) -> None:
    db.execute(delete(models.AuthSession).where(models.AuthSession.token_hash == hash_token(token)))
    db.commit()


def delete_user_sessions(db: Session, user_id: int, keep_token: str | None = None) -> None:
    """Explicit deletion (no reliance on a foreign key cascade). `keep_token` stays (own password change)."""
    stmt = delete(models.AuthSession).where(models.AuthSession.user_id == user_id)
    if keep_token:
        stmt = stmt.where(models.AuthSession.token_hash != hash_token(keep_token))
    db.execute(stmt)
    db.commit()


def delete_emergency_sessions(db: Session) -> None:
    db.execute(delete(models.AuthSession).where(models.AuthSession.user_id.is_(None)))
    db.commit()


def cleanup_expired(db: Session, limit: int = CLEANUP_BATCH) -> int:
    """Delete at most `limit` expired (absolute or idle) rows; returns how many."""
    moment = now()
    ids = db.execute(
        select(models.AuthSession.id)
        .where(or_(models.AuthSession.expires_at <= moment, models.AuthSession.last_seen_at <= moment - IDLE_TIMEOUT))
        .limit(limit)
    ).scalars().all()
    if not ids:
        return 0
    db.execute(delete(models.AuthSession).where(models.AuthSession.id.in_(ids)))
    db.commit()
    return len(ids)


def startup_cleanup(factory: Callable[[], Session]) -> None:
    """At every start: all emergency sessions go (env may have changed; no password fingerprint is stored) and a
    bounded batch of expired rows."""
    db = factory()
    try:
        delete_emergency_sessions(db)
        cleanup_expired(db)
    finally:
        db.close()
