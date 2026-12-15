"""One shared login for the whole application: HTTP Basic, name and password from the environment.

Pure ASGI middleware (NOT BaseHTTPMiddleware) registered on the app, so it wraps every route, the generated docs
and anything mounted later. There is no bypass and no "disabled" mode. The Authorization header and the password
are never logged or echoed.
"""
import asyncio
import base64
import binascii
import secrets
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import settings

# A wrong or missing login waits this long before the 401 (slows down guessing). Tests set it to 0.
AUTH_FAILURE_DELAY_SECONDS = 1.0

CHALLENGE = 'Basic realm="Kniha jázd", charset="UTF-8"'
UNAUTHORIZED_BODY = {"detail": "Treba sa prihlásiť."}
CROSS_SITE_BODY = {"detail": "Požiadavka z inej stránky sa nepovolila."}

# Open without login, exactly these and nothing else: the uptime monitor (/health, also the Docker healthcheck)
# and the version check (/meta). Neither returns data of the application. Matching is exact: no prefix, no
# trailing slash, and a query string disqualifies the request.
EXEMPT_METHODS = frozenset({"GET", "HEAD"})
EXEMPT_PATHS = frozenset({"/health", "/meta"})

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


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


class BasicAuthMiddleware:
    def __init__(self, app: ASGIApp, username: str | None = None, password: str | None = None) -> None:
        self.app = app
        self._username = (settings.app_username if username is None else username).encode("utf-8")
        self._password = (settings.app_password if password is None else password).encode("utf-8")

    def _credentials_ok(self, scope: Scope) -> bool:
        name, password = _parse_basic(_header(scope, b"authorization"))
        # both parts are always compared: no early exit between name and password
        name_ok = secrets.compare_digest(name, self._username)
        password_ok = secrets.compare_digest(password, self._password)
        return name_ok & password_ok

    @staticmethod
    def _is_exempt(scope: Scope) -> bool:
        return (
            scope["method"] in EXEMPT_METHODS
            and scope["path"] in EXEMPT_PATHS
            and not scope.get("query_string")
        )

    @staticmethod
    def _is_cross_site(scope: Scope) -> bool:
        if scope["method"] in SAFE_METHODS:
            return False
        fetch_site = _header(scope, b"sec-fetch-site")
        if fetch_site is not None:
            # a browser sets it and a page cannot forge it; decided by it alone (a proxy may change Host)
            return fetch_site.strip().lower() not in ("same-origin", "none")
        # no Sec-Fetch headers (e.g. Chrome on a plain-HTTP LAN address): Origin, when sent, must equal Host
        origin = _header(scope, b"origin")
        if origin is not None:
            host = _header(scope, b"host") or ""
            try:
                origin_host = urlsplit(origin).netloc
            except ValueError:
                return True
            if not origin_host or origin_host.lower() != host.strip().lower():
                return True
        return False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope["type"]
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind == "http":
            if self._is_exempt(scope):
                await self.app(scope, receive, send)
                return
            if not self._credentials_ok(scope):
                await asyncio.sleep(AUTH_FAILURE_DELAY_SECONDS)
                response = JSONResponse(UNAUTHORIZED_BODY, status_code=401)
                # Starlette would encode header values as latin-1; the challenge declares charset="UTF-8", so send UTF-8 bytes.
                response.raw_headers.append((b"www-authenticate", CHALLENGE.encode("utf-8")))
                await response(scope, receive, send)
                return
            if self._is_cross_site(scope):
                await JSONResponse(CROSS_SITE_BODY, status_code=403)(scope, receive, send)
                return
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            # the app has no websocket; deny anyway unless the credentials are right
            if not self._credentials_ok(scope):
                await asyncio.sleep(AUTH_FAILURE_DELAY_SECONDS)
                await receive()  # websocket.connect
                await send({"type": "websocket.close", "code": 1008})
                return
        await self.app(scope, receive, send)
