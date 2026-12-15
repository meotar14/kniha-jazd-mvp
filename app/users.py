"""/users: web-managed accounts (admin only). The emergency account is shown read-only and never stored.

Names: ASCII letters, digits, `.`, `_`, `-`, 3-32 chars, unique after casefold, never the emergency name. Passwords
are at least 15 characters. Bodies are parsed by hand (4 KiB cap) so no value is echoed in an error. Nothing here
returns a hash, a token or a password; INFO log lines name the acting admin and the target, never a secret.
"""
import logging
import re
import unicodedata
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

from . import models, passwords, sessions
from .auth import require_admin
from .auth_routes import MIN_WEB_PASSWORD_LENGTH, QUEUE_RETRY_SECONDS, _read_json, name_key, throttle
from .config import settings
from .db import get_db

log = logging.getLogger("kniha_jazd.auth")
router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])

NAME_RE = re.compile(r"[A-Za-z0-9._-]{3,32}", re.ASCII)
ROLES = ("admin", "user")
MAX_DISPLAY_NAME = 128
NAME_RULE = "Meno môže obsahovať len písmená bez diakritiky, číslice, bodku, podčiarkovník a pomlčku (3 až 32 znakov)."
SELF_CHANGE = "Sám seba nemôžeš vypnúť ani zmeniť na bežného používateľa."


def _bad(message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def serialize(user: models.User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "display_name": user.display_name or user.name,
        "role": user.role,
        "is_active": bool(user.is_active),
        "must_change_password": bool(user.must_change_password),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat(),
        "locked_for_seconds": throttle.remaining(user.name_key),
    }


def _actor(request: Request) -> str:
    return request.scope.get("auth_user") or "?"


async def _body(request: Request) -> dict:
    data = await _read_json(request)
    if data is None:
        raise _bad("Neplatné údaje.")
    return data


def _display_name(value, fallback: str) -> str:
    if value is None:
        return fallback
    if not isinstance(value, str):
        raise _bad("Neplatné údaje.")
    text = value.strip()
    if len(text) > MAX_DISPLAY_NAME:
        raise _bad("Zobrazované meno je príliš dlhé.")
    return text or fallback


def _check_password(value) -> str:
    if not isinstance(value, str) or len(unicodedata.normalize("NFC", value)) < MIN_WEB_PASSWORD_LENGTH:
        raise _bad("Heslo musí mať aspoň 15 znakov.")
    return value


async def _hash(password: str) -> str:
    try:
        return await passwords.hash_password(password)
    except passwords.PasswordTooLong:
        raise _bad("Heslo je príliš dlhé.") from None
    except passwords.HashBusy:
        raise HTTPException(status_code=429, detail="Server je zaneprázdnený, skús to za chvíľu.",
                            headers={"Retry-After": str(QUEUE_RETRY_SECONDS)}) from None


def warn_emergency_name_collision(factory) -> None:
    """Start-up check, best effort: a web user whose name equals the emergency name (after casefold) is confusing
    (the emergency account wins at login). Logs a WARNING without the name; any error is ignored, start is never blocked."""
    try:
        db = factory()
        try:
            clash = db.execute(select(models.User.id).where(models.User.name_key == settings.app_username.casefold())).first()
        finally:
            db.close()
        if clash:
            log.warning("Existuje používateľ s rovnakým menom ako núdzový účet. Núdzový účet má pri prihlásení prednosť; premenuj alebo zmaž toho používateľa.")
    except Exception:  # noqa: BLE001 - must never block the start
        pass


def _get(db: Session, user_id: int) -> models.User:
    user = db.get(models.User, user_id)
    if user is None:
        raise _bad("Používateľ neexistuje.", 404)
    return user


@router.get("")
def list_users(db: Session = Depends(get_db)) -> dict:
    users = db.execute(select(models.User).order_by(models.User.id)).scalars().all()
    return {"emergency": {"name": settings.app_username}, "users": [serialize(u) for u in users]}


def _create(db: Session, name: str, display_name: str, role: str, pw_hash: str) -> models.User:
    key = name.casefold()
    if db.execute(select(models.User.id).where(models.User.name_key == key)).first():
        raise _bad("Meno už existuje.", 409)
    user = models.User(name=name, name_key=key, display_name=display_name, password_hash=pw_hash, role=role,
                       is_active=True, must_change_password=True, created_at=datetime.utcnow())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _bad("Meno už existuje.", 409) from None
    db.refresh(user)
    return user


@router.post("", status_code=201)
async def create_user(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    data = await _body(request)
    name, role = data.get("name"), data.get("role")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise _bad(NAME_RULE)
    if name.casefold() == settings.app_username.casefold():
        raise _bad("Toto meno je vyhradené pre núdzový účet.", 409)
    if role not in ROLES:
        raise _bad("Rola musí byť admin alebo user.")
    display_name = _display_name(data.get("display_name"), name)
    password = _check_password(data.get("password"))
    pw_hash = await _hash(password)
    user = await run_in_threadpool(_create, db, name, display_name, role, pw_hash)
    log.info("user created: %s by %s (role %s)", user.name, _actor(request), user.role)
    return JSONResponse(serialize(user), status_code=201)


def _update(db: Session, user_id: int, fields: dict, actor_id: int | None, actor: str) -> dict:
    user = _get(db, user_id)
    is_self = actor_id is not None and actor_id == user.id
    if is_self and (fields.get("is_active") is False or fields.get("role") == "user"):
        raise _bad(SELF_CHANGE)
    if "display_name" in fields:
        user.display_name = fields["display_name"] or user.name
    if "role" in fields and fields["role"] != user.role:
        user.role = fields["role"]
        log.info("role changed: %s -> %s by %s", user.name, user.role, actor)
    if "is_active" in fields and fields["is_active"] != bool(user.is_active):
        user.is_active = fields["is_active"]
        log.info("user %s: %s by %s", "enabled" if user.is_active else "disabled", user.name, actor)
    db.commit()
    if not user.is_active:
        sessions.delete_user_sessions(db, user.id)
    db.refresh(user)
    return serialize(user)


@router.put("/{user_id}")
async def update_user(user_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    data = await _body(request)
    fields: dict = {}
    if "role" in data:
        if data["role"] not in ROLES:
            raise _bad("Rola musí byť admin alebo user.")
        fields["role"] = data["role"]
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            raise _bad("Neplatné údaje.")
        fields["is_active"] = data["is_active"]
    if "display_name" in data:
        fields["display_name"] = _display_name(data["display_name"], "")
    if not fields:
        raise _bad("Neplatné údaje.")
    context = request.scope["auth"]
    return await run_in_threadpool(_update, db, user_id, fields, context.user_id, _actor(request))


def _set_password(db: Session, user_id: int, pw_hash: str) -> str:
    user = _get(db, user_id)
    user.password_hash = pw_hash
    user.must_change_password = True
    db.commit()
    sessions.delete_user_sessions(db, user.id)
    return user.name


@router.put("/{user_id}/password", status_code=204)
async def reset_password(user_id: int, request: Request, db: Session = Depends(get_db)) -> Response:
    data = await _body(request)
    if request.scope["auth"].user_id == user_id:
        raise _bad("Svoje heslo meň v časti Môj účet.")
    await run_in_threadpool(_get, db, user_id)  # 404 before any hashing
    password = _check_password(data.get("password"))
    pw_hash = await _hash(password)
    name = await run_in_threadpool(_set_password, db, user_id, pw_hash)
    log.info("password reset: %s by %s", name, _actor(request))
    return Response(status_code=204)


@router.post("/{user_id}/unlock", status_code=204)
def unlock(user_id: int, request: Request, db: Session = Depends(get_db)) -> Response:
    user = _get(db, user_id)
    throttle.clear(user.name_key)
    log.info("wait cleared: %s by %s", user.name, _actor(request))
    return Response(status_code=204)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, request: Request, db: Session = Depends(get_db)) -> Response:
    user = _get(db, user_id)
    if request.scope["auth"].user_id == user.id:
        raise _bad("Sám seba nemôžeš zmazať.")
    name, key = user.name, user.name_key
    sessions.delete_user_sessions(db, user.id)
    db.delete(user)
    db.commit()
    throttle.clear(key)
    log.info("user deleted: %s by %s", name, _actor(request))
    return Response(status_code=204)
