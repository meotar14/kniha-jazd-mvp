"""/auth/login, /auth/logout, /auth/session, /auth/password (wire format: see the 0.8.0 API contract).

Rules that matter here: every failed login does exactly ONE scrypt and returns the SAME generic message (a dummy hash
for unknown names, disabled users and the emergency account); the per-name wait is in memory only, with one code path
for real and unknown names; the emergency account is never name-locked; request bodies are read by hand (4 KiB cap)
so no submitted value can ever be echoed in a 400/422 or a log line. Database sessions are short and are closed
before any hashing or waiting (a login flood must not hold pool connections).
"""
import asyncio
import json
import logging
import math
import secrets
import threading
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from time import monotonic
from typing import Any, Callable

import anyio
from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse, Response

from . import auth, models, passwords, receipts, sessions
from .config import settings

log = logging.getLogger("kniha_jazd.auth")
router = APIRouter(prefix="/auth", tags=["auth"])

MAX_BODY_BYTES = 4096
MIN_WEB_PASSWORD_LENGTH = 15
MAX_FAILURES = 10
LOCK_SECONDS = 60
FAILURE_MEMORY_SECONDS = 900  # failures older than this are forgotten
MAX_TRACKED_NAMES = 2048
QUEUE_RETRY_SECONDS = 2

GENERIC_FAILURE = {"detail": "Meno alebo heslo nie je správne."}
BAD_LOGIN_BODY = {"detail": "Zadaj meno a heslo."}
BAD_PASSWORD_BODY = {"detail": "Zadaj súčasné a nové heslo."}
UNAVAILABLE = {"detail": "Server je dočasne nedostupný, skús to znova."}


class NameThrottle:
    """10 wrong passwords for a name = a flat 60 s wait. Memory only, bounded, one path for every name."""

    def __init__(self) -> None:
        self._entries: OrderedDict[str, list[float]] = OrderedDict()  # key -> [failures, last_failure, locked_until]
        self._lock = threading.Lock()  # the event loop and the worker threads (admin unlock/delete) both touch it

    def __len__(self) -> int:
        return len(self._entries)

    def clear(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._entries.clear()
            else:
                self._entries.pop(key, None)

    def remaining(self, key: str) -> int:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return 0
            left = entry[2] - monotonic()
            return math.ceil(left) if left > 0 else 0

    def failed(self, key: str) -> None:
        with self._lock:
            self._failed_locked(key)

    def _failed_locked(self, key: str) -> None:
        moment = monotonic()
        entry = self._entries.get(key)
        if entry is None or (entry[2] <= moment and moment - entry[1] > FAILURE_MEMORY_SECONDS) or (0 < entry[2] <= moment):
            entry = [0, moment, 0.0]
        entry[0] += 1
        entry[1] = moment
        if entry[0] >= MAX_FAILURES:
            entry[0] = 0
            entry[2] = moment + LOCK_SECONDS
        self._entries[key] = entry
        self._entries.move_to_end(key)
        while len(self._entries) > MAX_TRACKED_NAMES:
            self._evict_one(moment)

    def _evict_one(self, moment: float) -> None:
        for key, entry in self._entries.items():  # oldest unlocked entry first, else the oldest
            if entry[2] <= moment:
                del self._entries[key]
                return
        self._entries.popitem(last=False)


throttle = NameThrottle()


def name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name.strip()).casefold()[:64]


@dataclass
class _Account:
    user_id: int
    name: str
    display_name: str
    role: str
    password_hash: str
    must_change: bool


# ---- helpers ------------------------------------------------------------------------------------------------

async def _read_json(request: Request) -> dict | None:
    """The body as a dict, or None for anything else (too big, not JSON, not an object)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        return None
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            return None
        chunks.append(chunk)
    try:
        data = json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def _factory(request: Request) -> Callable:
    return request.app.state.session_factory


async def _db(request: Request, fn: Callable[..., Any], *args: Any) -> Any:
    """Run a short synchronous DB job in a worker thread with its own session (closed before returning)."""
    factory = _factory(request)

    def job():
        db = factory()
        try:
            return fn(db, *args)
        finally:
            db.close()

    return await anyio.to_thread.run_sync(job)


def _busy_reply() -> JSONResponse:
    """The hash queue is full: not a lock, so a different body (the page must not show a lock countdown)."""
    return JSONResponse({"detail": "Server je zaneprázdnený, skús to za chvíľu.", "retry_after": QUEUE_RETRY_SECONDS, "busy": True},
                        status_code=429, headers={"Retry-After": str(QUEUE_RETRY_SECONDS)})


def _wait_reply(seconds: int) -> JSONResponse:
    seconds = max(1, int(seconds))
    return JSONResponse({"detail": f"Prihlásenie je dočasne zamknuté, skús o {seconds} s.", "retry_after": seconds},
                        status_code=429, headers={"Retry-After": str(seconds)})


def _context_body(ctx: sessions.AuthContext) -> dict:
    return {"name": ctx.name, "display_name": ctx.display_name, "role": ctx.role, "emergency": ctx.emergency,
            "must_change_password": ctx.must_change_password}


def _is_emergency_name(name: str) -> bool:
    return secrets.compare_digest(name.encode("utf-8"), settings.app_username.encode("utf-8"))


async def _failure_delay() -> None:
    await asyncio.sleep(auth.AUTH_FAILURE_DELAY_SECONDS)


# ---- login --------------------------------------------------------------------------------------------------

def _load_account(db, key: str) -> _Account | None:
    user = db.execute(select(models.User).where(models.User.name_key == key)).scalar_one_or_none()
    if user is None or not user.is_active:
        return None  # disabled behaves like unknown: same dummy work, same message
    return _Account(user.id, user.name, user.display_name or user.name, user.role, user.password_hash, bool(user.must_change_password))


def _open_session(db, user_id: int | None) -> str:
    token = sessions.create_session(db, user_id)
    if user_id is not None:
        user = db.get(models.User, user_id)
        if user is not None:
            user.last_login_at = sessions.now()
            db.commit()
    return token


def _login_ok(request: Request, token: str, body: dict) -> JSONResponse:
    response = JSONResponse({**body, "features": receipts.features()})
    response.headers.append("set-cookie", auth.build_session_cookie(token, request.scope))
    return response


@router.post("/login")
async def login(request: Request) -> Response:
    data = await _read_json(request)
    name, password = (data or {}).get("name"), (data or {}).get("password")
    if not isinstance(name, str) or not isinstance(password, str) or not name.strip() or not password:
        return JSONResponse(BAD_LOGIN_BODY, status_code=400)
    name = name.strip()
    key = name_key(name)
    emergency = _is_emergency_name(name)
    try:
        if emergency:
            return await _login_emergency(request, password)
        wait = throttle.remaining(key)
        if wait:
            return _wait_reply(wait)  # also refused with the CORRECT password
        account = await _db(request, _load_account, key)
        stored = account.password_hash if account else passwords.dummy_hash()
        try:
            ok = await passwords.verify_password(password, stored)  # exactly one scrypt, real or dummy
        except passwords.HashBusy:
            return _busy_reply()
        if ok and account is not None:
            token = await _db(request, _open_session, account.user_id)
            throttle.clear(key)
            log.info("login ok: %s", account.name)
            return _login_ok(request, token, {"name": account.name, "display_name": account.display_name, "role": account.role,
                                              "emergency": False, "must_change_password": account.must_change})
        throttle.failed(key)
        log.info("login failed: %s", account.name if account else "(unknown name)")
        await _failure_delay()
        return JSONResponse(GENERIC_FAILURE, status_code=401)
    except SQLAlchemyError:
        log.warning("login: database error")
        return JSONResponse(UNAVAILABLE, status_code=503)


async def _login_emergency(request: Request, password: str) -> Response:
    # the emergency account never hashes and is never name-locked; wrong attempts spend the global failure budget
    if secrets.compare_digest(password.encode("utf-8"), settings.app_password.encode("utf-8")):
        token = await _db(request, _open_session, None)
        log.info("login ok: emergency account")
        return _login_ok(request, token, {"name": settings.app_username, "display_name": settings.app_username, "role": "admin",
                                          "emergency": True, "must_change_password": False})
    budget_wait = auth.BasicAuthMiddleware._failed_budget_wait()
    if budget_wait:
        return _wait_reply(budget_wait)
    auth.record_failed_basic()
    try:
        await passwords.verify_password(password, passwords.dummy_hash())  # same cost as any other failure
    except passwords.HashBusy:
        return _busy_reply()
    log.info("login failed: emergency account")
    await _failure_delay()
    return JSONResponse(GENERIC_FAILURE, status_code=401)


# ---- session / logout ---------------------------------------------------------------------------------------

@router.get("/session")
async def session(request: Request) -> Response:
    token = auth.session_token(request.scope)
    if not token:
        return JSONResponse(auth.UNAUTHORIZED_BODY, status_code=401)
    try:
        ctx = await anyio.to_thread.run_sync(sessions.lookup, _factory(request), token)
    except SQLAlchemyError:
        return JSONResponse(UNAVAILABLE, status_code=503)
    if ctx is None:
        return JSONResponse(auth.UNAUTHORIZED_BODY, status_code=401)
    return JSONResponse({**_context_body(ctx), "features": receipts.features()})


def _delete_token(db, token: str) -> None:
    sessions.delete_session(db, token)


@router.post("/logout")
async def logout(request: Request) -> Response:
    token = auth.session_token(request.scope)
    if token:
        try:
            await _db(request, _delete_token, token)
        except SQLAlchemyError:
            log.warning("logout: database error, the cookie is removed anyway")
    response = Response(status_code=204)
    response.headers.append("set-cookie", auth.build_delete_cookie(request.scope))
    return response


# ---- own password -------------------------------------------------------------------------------------------

def _load_user_for_password(db, user_id: int):
    user = db.get(models.User, user_id)
    return None if user is None else (user.password_hash, user.name)


def _store_new_password(db, user_id: int, new_hash: str, keep_token: str) -> None:
    user = db.get(models.User, user_id)
    if user is None:
        return
    user.password_hash = new_hash
    user.must_change_password = False
    db.commit()
    sessions.delete_user_sessions(db, user_id, keep_token=keep_token)


@router.post("/password")
async def change_password(request: Request) -> Response:
    ctx: sessions.AuthContext = request.scope["auth"]
    if ctx.emergency or ctx.user_id is None:
        return JSONResponse({"detail": "Núdzový účet sa mení v nastaveniach servera."}, status_code=403)
    data = await _read_json(request)
    current, new = (data or {}).get("current_password"), (data or {}).get("new_password")
    if not isinstance(current, str) or not isinstance(new, str) or not current or not new:
        return JSONResponse(BAD_PASSWORD_BODY, status_code=400)
    key = name_key(ctx.name)
    try:
        wait = throttle.remaining(key)
        if wait:
            return _wait_reply(wait)
        loaded = await _db(request, _load_user_for_password, ctx.user_id)
        if loaded is None:
            return JSONResponse(auth.UNAUTHORIZED_BODY, status_code=401)
        try:
            ok = await passwords.verify_password(current, loaded[0])
        except passwords.HashBusy:
            return _busy_reply()
        if not ok:
            throttle.failed(key)
            log.info("password change refused: wrong current password: %s", ctx.name)
            return JSONResponse({"detail": "Súčasné heslo nie je správne."}, status_code=400)
        throttle.clear(key)
        if len(unicodedata.normalize("NFC", new)) < MIN_WEB_PASSWORD_LENGTH:
            return JSONResponse({"detail": "Nové heslo musí mať aspoň 15 znakov."}, status_code=400)
        if unicodedata.normalize("NFC", new) == unicodedata.normalize("NFC", current):
            return JSONResponse({"detail": "Nové heslo musí byť iné ako súčasné."}, status_code=400)
        try:
            new_hash = await passwords.hash_password(new)
        except passwords.PasswordTooLong:
            return JSONResponse({"detail": "Nové heslo je príliš dlhé."}, status_code=400)
        except passwords.HashBusy:
            return _busy_reply()
        await _db(request, _store_new_password, ctx.user_id, new_hash, _own_token(request))
        log.info("password changed: %s", ctx.name)
        return Response(status_code=204)
    except SQLAlchemyError:
        log.warning("password change: database error")
        return JSONResponse(UNAVAILABLE, status_code=503)


def _own_token(request: Request) -> str:
    return auth.session_token(request.scope)
