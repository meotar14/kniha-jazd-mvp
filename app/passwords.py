"""Password hashing with the standard library only (hashlib.scrypt), plus a bounded admission queue.

Stored format: `scrypt$n$r$p$salt_hex$hash_hex`. The cost parameters are read from the stored string, so the
default can be raised later without breaking old hashes. Passwords are NFC-normalised and capped at 1024 bytes.
Nothing here logs or returns a password.
"""
import asyncio
import hashlib
import secrets
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from .config import hash_concurrency_from_env

SCRYPT_N = 2**16
SCRYPT_R = 8
SCRYPT_P = 2
# The cost used for NEW hashes and for the dummy work; a module variable so the tests can lower it (opt-in fixture).
COST: tuple[int, int, int] = (SCRYPT_N, SCRYPT_R, SCRYPT_P)
SALT_BYTES = 16
HASH_BYTES = 32
MAX_PASSWORD_BYTES = 1024
MAX_WAITING = 4
# 64 MiB for the default cost (128 * N * r * p stays inside); explicit so scrypt never fails on the OpenSSL default
SCRYPT_MAXMEM = 256 * 1024 * 1024
# a stored hash may ask for at most this much; protects against a corrupted or hostile value
_MAX_N = 2**20
_MAX_R = 32
_MAX_P = 16


class PasswordTooLong(ValueError):
    """The password is longer than 1024 bytes."""


class HashBusy(RuntimeError):
    """All hash slots and the whole waiting queue are taken; the caller answers 429 at once."""


def _normalise(password: str) -> bytes:
    return unicodedata.normalize("NFC", password).encode("utf-8")


def _scrypt(password: bytes, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password, salt=salt, n=n, r=r, p=p, dklen=HASH_BYTES, maxmem=SCRYPT_MAXMEM)


def hash_password_sync(password: str, n: int | None = None, r: int | None = None, p: int | None = None) -> str:
    n, r, p = (COST[0] if n is None else n), (COST[1] if r is None else r), (COST[2] if p is None else p)
    raw = _normalise(password)
    if len(raw) > MAX_PASSWORD_BYTES:
        raise PasswordTooLong("password too long")
    salt = secrets.token_bytes(SALT_BYTES)
    return f"scrypt${n}${r}${p}${salt.hex()}${_scrypt(raw, salt, n, r, p).hex()}"


def _parse(stored: Any) -> tuple[int, int, int, bytes, bytes] | None:
    try:
        if not isinstance(stored, str):
            return None
        parts = stored.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return None
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt, digest = bytes.fromhex(parts[4]), bytes.fromhex(parts[5])
        if not (2 <= n <= _MAX_N and n & (n - 1) == 0 and 1 <= r <= _MAX_R and 1 <= p <= _MAX_P):
            return None
        if 128 * r * (n + p) > SCRYPT_MAXMEM:  # would make hashlib.scrypt raise: treat as malformed
            return None
        if not salt or not digest:
            return None
        return n, r, p, salt, digest
    except (ValueError, TypeError):
        return None


def verify_password_sync(password: str, stored: str | None) -> bool:
    """True only for the right password. A missing or malformed hash, or a too long password, still costs exactly
    one scrypt (with the default cost) and answers False, so the work does not tell the cases apart."""
    raw = _normalise(password)
    parsed = _parse(stored)
    if parsed is None or len(raw) > MAX_PASSWORD_BYTES:
        _scrypt(raw[:MAX_PASSWORD_BYTES], _DUMMY_SALT, *COST)
        return False
    n, r, p, salt, digest = parsed
    return secrets.compare_digest(_scrypt(raw, salt, n, r, p), digest)


_DUMMY_SALT = secrets.token_bytes(SALT_BYTES)
_DUMMY_DIGEST = secrets.token_bytes(HASH_BYTES)


def dummy_hash() -> str:
    """A valid-looking hash of a random value nobody knows, at the current cost: verified when the name is unknown
    or the account is off, so every failed login does exactly one scrypt."""
    n, r, p = COST
    return f"scrypt${n}${r}${p}${_DUMMY_SALT.hex()}${_DUMMY_DIGEST.hex()}"


class HashLimiter:
    """At most `concurrency` hashes run at once (own thread pool); at most `max_waiting` more callers wait; any
    further caller gets HashBusy immediately. The semaphore belongs to the running event loop (created lazily
    per loop), the waiting counter is a plain int changed without an await between check and increment."""

    def __init__(self, concurrency: int, max_waiting: int = MAX_WAITING) -> None:
        self.concurrency = max(1, int(concurrency))
        self.max_waiting = max(0, int(max_waiting))
        self._waiting = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._semaphore: asyncio.Semaphore | None = None
        self._pool = ThreadPoolExecutor(max_workers=self.concurrency, thread_name_prefix="kj-hash")

    def _sem(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        if self._semaphore is None or self._loop is not loop:
            self._loop, self._semaphore, self._waiting = loop, asyncio.Semaphore(self.concurrency), 0
        return self._semaphore

    async def run(self, fn: Callable[..., Any], *args: Any) -> Any:
        sem = self._sem()
        waited = False
        if sem.locked():
            if self._waiting >= self.max_waiting:
                raise HashBusy("hash queue full")
            self._waiting += 1
            waited = True
        try:
            await sem.acquire()
        finally:
            if waited:
                self._waiting -= 1
        try:
            return await asyncio.get_running_loop().run_in_executor(self._pool, fn, *args)
        finally:
            sem.release()


limiter = HashLimiter(hash_concurrency_from_env(), MAX_WAITING)


async def hash_password(password: str) -> str:
    return await limiter.run(hash_password_sync, password)


async def verify_password(password: str, stored: str | None) -> bool:
    return await limiter.run(verify_password_sync, password, stored)
