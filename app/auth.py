"""Authentication in ONE place: a pure ASGI middleware, the only middleware of the application.

Who gets in:
- a valid session cookie `kj_session` (looked up in a worker thread; the DB session is closed before the app runs),
- else HTTP Basic for the emergency account (APP_USERNAME/APP_PASSWORD) ONLY, accepted silently. `WWW-Authenticate`
  is never sent, so no browser shows its own login box. Basic never touches the database.
A valid cookie wins; Basic is looked at only when there is no valid cookie. A bad or stale Basic header never blocks
the exempt paths. There is no bypass and no "disabled" mode. Passwords, tokens and Authorization headers are never
logged or echoed.
"""
import asyncio
import base64
import binascii
import logging
import math
import secrets
from collections import deque
from time import monotonic
from urllib.parse import urlsplit

import anyio
from fastapi import HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from . import sessions
from .config import settings

log = logging.getLogger("kniha_jazd.auth")

# A wrong login (credentials were sent) waits this long before the 401 (slows down guessing). Tests set it to 0.
# Nothing sent at all is answered at once.
AUTH_FAILURE_DELAY_SECONDS = 1.0
# Global budget for FAILED emergency attempts (HTTP Basic AND /auth/login): sustained 1 per second and at most 30 per
# minute across everyone. The emergency account is the weakest one (always admin, its name is discoverable), so this
# caps guessing at ~1800 tries an hour whatever the attacker does. Beyond the budget: an immediate 429 with
# Retry-After and no sleep. Refusals are not counted. It never locks the account: a correct password always passes.
FAILED_BUDGET_PER_SECOND = 1
FAILED_BUDGET_PER_MINUTE = 30

COOKIE_NAME = "kj_session"
MAX_TOKEN_LENGTH = 128
UNAUTHORIZED_BODY = {"detail": "Treba sa prihlásiť."}
CROSS_SITE_BODY = {"detail": "Požiadavka z inej stránky sa nepovolila."}
UNAVAILABLE_BODY = {"detail": "Server je dočasne nedostupný, skús to znova."}
MUST_CHANGE_BODY = {"detail": "Najprv si zmeň heslo."}


def too_many_body(seconds: int) -> dict:
    return {"detail": "Príliš veľa neúspešných pokusov, skús o chvíľu.", "retry_after": seconds}


# Open without login, exactly these and nothing else. GET/HEAD /health and /meta (no query string allowed), GET/HEAD
# /ui (static shell, a query string is fine) and / (302 to /ui), plus the three auth routes that must work without
# a session. Matching is exact: no prefix, no trailing slash.
SAFE_READ = frozenset({"GET", "HEAD"})
EXEMPT_NO_QUERY = frozenset({"/health", "/meta"})
EXEMPT_ANY_QUERY = frozenset({"/ui", "/ui/", "/"})
EXEMPT_AUTH = frozenset({("POST", "/auth/login"), ("POST", "/auth/logout"), ("GET", "/auth/session")})

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

_failed_basic: deque[float] = deque(maxlen=64)


def reset_state() -> None:
    """Forget the failure budget (the tests call it between tests; there is no other caller)."""
    _failed_basic.clear()


def record_failed_basic() -> None:
    """Spend one unit of the global failure budget (also used by failed emergency logins)."""
    _failed_basic.append(monotonic())


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers") or []:
        if key == name:
            return value.decode("latin-1")
    return None


def _parse_basic(value: str | None) -> tuple[bytes, bytes]:
    """(name, password) as UTF-8 bytes, split at the FIRST colon (RFC 7617). Never raises; anything unusable
    gives two empty parts, which the caller still compares (so the work done does not depend on the input)."""
    try:
        if not value:
            return b"", b""
        scheme, _, token = value.partition(" ")
        if scheme.lower() != "basic":
            return b"", b""
        decoded = base64.b64decode(token.strip().encode("ascii"), validate=True)
        name, colon, password = decoded.partition(b":")
        if not colon:
            return b"", b""
        return name, password
    except (ValueError, binascii.Error, UnicodeError):
        return b"", b""


def session_token(scope: Scope) -> str:
    """The `kj_session` cookie value or "" (also for an absurdly long value)."""
    raw = _header(scope, b"cookie")
    if not raw:
        return ""
    for part in raw.split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE_NAME:
            value = value.strip()
            return value if 0 < len(value) <= MAX_TOKEN_LENGTH else ""
    return ""


# ---- cookie -------------------------------------------------------------------------------------------------

def _wants_secure(scope: Scope, public_origin: str) -> bool:
    if scope.get("scheme") == "https":
        return True
    if public_origin.lower().startswith("https://"):
        host = (_header(scope, b"host") or "").strip().lower()
        return host == public_origin.partition("://")[2].lower()
    return False


def _cookie(value: str, max_age: int, scope: Scope, public_origin: str | None) -> str:
    origin = settings.app_public_origin if public_origin is None else public_origin
    parts = [f"{COOKIE_NAME}={value}", "HttpOnly", "SameSite=Strict", "Path=/", f"Max-Age={max_age}"]
    if max_age == 0:
        parts.append("Expires=Thu, 01 Jan 1970 00:00:00 GMT")
    if _wants_secure(scope, origin):
        parts.append("Secure")
    return "; ".join(parts)


def build_session_cookie(token: str, scope: Scope, public_origin: str | None = None) -> str:
    return _cookie(token, sessions.COOKIE_MAX_AGE_SECONDS, scope, public_origin)


def build_delete_cookie(scope: Scope, public_origin: str | None = None) -> str:
    return _cookie("", 0, scope, public_origin)


# ---- middleware -----------------------------------------------------------------------------------------------

class BasicAuthMiddleware:
    """Name kept for compatibility (it still carries the emergency Basic path); it also does the cookie sessions."""

    def __init__(self, app: ASGIApp, username: str | None = None, password: str | None = None) -> None:
        self.app = app
        self._username = (settings.app_username if username is None else username).encode("utf-8")
        self._password = (settings.app_password if password is None else password).encode("utf-8")

    def _emergency_basic_ok(self, scope: Scope) -> bool:
        name, password = _parse_basic(_header(scope, b"authorization"))
        # both parts are always compared: no early exit between name and password
        name_ok = secrets.compare_digest(name, self._username)
        password_ok = secrets.compare_digest(password, self._password)
        return name_ok & password_ok

    @staticmethod
    def _is_exempt(scope: Scope) -> bool:
        method, path, query = scope["method"], scope["path"], scope.get("query_string")
        if method in SAFE_READ:
            if path in EXEMPT_NO_QUERY and not query:
                return True
            if path in EXEMPT_ANY_QUERY:
                return True
        return (method, path) in EXEMPT_AUTH

    @staticmethod
    def _is_cross_site(scope: Scope, public_origin: str | None = None) -> bool:
        if scope["method"] in SAFE_METHODS:
            return False
        fetch_site = _header(scope, b"sec-fetch-site")
        if fetch_site is not None:
            # a browser sets it and a page cannot forge it; decided by it alone (a proxy may change Host)
            return fetch_site.strip().lower() not in ("same-origin", "none")
        # no Sec-Fetch headers (e.g. Chrome on a plain-HTTP LAN address): Origin, when sent, must match
        origin = _header(scope, b"origin")
        if origin is None:
            return False
        host = (_header(scope, b"host") or "").strip().lower()
        public = (settings.app_public_origin if public_origin is None else public_origin).lower()
        try:
            parts = urlsplit(origin)
            origin_host = parts.netloc.lower()
        except ValueError:
            return True
        if not origin_host:  # "null", empty, malformed
            return True
        if public and host == public.partition("://")[2]:
            # the request carries the public host: scheme, host and port must all match (http != https)
            return f"{parts.scheme.lower()}://{origin_host}" != public
        return origin_host != host

    @staticmethod
    def _failed_budget_wait() -> int:
        """0 when another failed attempt may be processed, else the seconds until it may."""
        moment = monotonic()
        while _failed_basic and moment - _failed_basic[0] >= 60.0:
            _failed_basic.popleft()
        wait = 0
        if sum(1 for t in _failed_basic if moment - t < 1.0) >= FAILED_BUDGET_PER_SECOND:
            wait = 1
        if len(_failed_basic) >= FAILED_BUDGET_PER_MINUTE:
            wait = max(wait, math.ceil(60.0 - (moment - _failed_basic[0])))
        return max(wait, 1) if wait else 0

    @classmethod
    def _failed_budget_spent(cls) -> bool:
        return cls._failed_budget_wait() > 0

    @staticmethod
    async def _reply(scope: Scope, receive: Receive, send: Send, status: int, body: dict, headers: dict | None = None) -> None:
        await JSONResponse(body, status_code=status, headers=headers)(scope, receive, send)

    async def _lookup(self, scope: Scope, token: str):
        factory = scope["app"].state.session_factory  # missing in a test = AttributeError on purpose, not a 503
        return await anyio.to_thread.run_sync(sessions.lookup, factory, token)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope["type"]
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            # the app has no websocket: always deny
            await receive()  # websocket.connect
            await send({"type": "websocket.close", "code": 1008})
            return
        if kind != "http":
            await self.app(scope, receive, send)
            return

        # CSRF first, before any credentials are looked at (also for POST /auth/login and /auth/logout)
        if self._is_cross_site(scope):
            await self._reply(scope, receive, send, 403, CROSS_SITE_BODY)
            return
        if self._is_exempt(scope):
            await self.app(scope, receive, send)
            return

        context = None
        db_error = False
        token = session_token(scope)
        if token:
            try:
                context = await self._lookup(scope, token)
            except SQLAlchemyError:
                db_error = True
                log.warning("session lookup failed: database error")
        if context is None:
            sent = _header(scope, b"authorization") is not None
            if sent and self._emergency_basic_ok(scope):
                context = sessions.emergency_context("")
                log.info("emergency account used HTTP Basic: %s %r", scope["method"], scope["path"])
            elif db_error:
                await self._reply(scope, receive, send, 503, UNAVAILABLE_BODY)
                return
            elif not sent:
                await self._reply(scope, receive, send, 401, UNAUTHORIZED_BODY)  # nothing sent: no delay
                return
            else:
                wait = self._failed_budget_wait()
                if wait:
                    await self._reply(scope, receive, send, 429, too_many_body(wait), {"Retry-After": str(wait)})
                    return
                record_failed_basic()
                await asyncio.sleep(AUTH_FAILURE_DELAY_SECONDS)
                await self._reply(scope, receive, send, 401, UNAUTHORIZED_BODY)
                return
        if context.must_change_password and not scope["path"].startswith("/auth/"):
            await self._reply(scope, receive, send, 403, MUST_CHANGE_BODY)
            return
        scope["auth"] = context
        scope["auth_user"] = context.name
        await self.app(scope, receive, send)


AuthMiddleware = BasicAuthMiddleware

NO_STORE_EXEMPT_PATHS = ("/", "/ui", "/ui/", "/health", "/meta")
NO_STORE_EXEMPT_PREFIXES = ("/assets/",)


def _wants_no_store(path: str) -> bool:
    """Every answer carries personal data or a session except the static shell, the assets, /health, /meta and the
    redirect at "/": those are exempt (the page and the assets keep their own revalidation rules)."""
    return path not in NO_STORE_EXEMPT_PATHS and not path.startswith(NO_STORE_EXEMPT_PREFIXES)


class NoStoreMiddleware:
    """Adds `Cache-Control: no-store` to the answers (also 401/403/404/422) of every route except the exempt ones above, so neither a shared cache nor
    the browser's back-forward cache keeps them. A route that already set its own Cache-Control keeps it."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or not _wants_no_store(scope.get("path", "")):
            await self.app(scope, receive, send)
            return

        async def send_with_header(message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if not any(name.lower() == b"cache-control" for name, _ in headers):
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_header)


NOT_ADMIN_BODY = "Na túto akciu treba oprávnenie správcu."


def require_admin(request: Request) -> None:
    """Dependency for admin-only routes. The role comes from the middleware (read from `users` on every request);
    the emergency account is always admin. No context at all (a route outside the middleware) is refused too."""
    context = request.scope.get("auth")
    if context is None or context.role != "admin":
        raise HTTPException(status_code=403, detail=NOT_ADMIN_BODY)
