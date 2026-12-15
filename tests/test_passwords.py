"""0.8.0 B1: scrypt password hashing (stdlib only), bounded admission. Invented values only."""
import asyncio
import hashlib
import time
import unicodedata

import pytest

from app import passwords

FAST = dict(n=2**10, r=8, p=1)  # cheap parameters for most tests; the format carries them


def test_default_parameters_and_stored_format():
    stored = passwords.hash_password_sync("Dlhe-Heslo-1234567")
    parts = stored.split("$")
    assert parts[0] == "scrypt" and parts[1:4] == [str(2**16), "8", "2"]
    assert len(parts) == 6 and len(parts[4]) == 32 and len(parts[5]) == 64  # 16-byte salt, 32-byte hash as hex
    assert "Dlhe-Heslo-1234567" not in stored


def test_round_trip_and_wrong_password():
    stored = passwords.hash_password_sync("správne-heslo-123", **FAST)
    assert passwords.verify_password_sync("správne-heslo-123", stored) is True
    assert passwords.verify_password_sync("správne-heslo-124", stored) is False
    assert passwords.verify_password_sync("", stored) is False


def test_salt_is_random_per_hash():
    assert passwords.hash_password_sync("x" * 16, **FAST) != passwords.hash_password_sync("x" * 16, **FAST)


def test_parameters_are_parsed_from_the_stored_string():
    low = passwords.hash_password_sync("param-heslo-12345", n=2**9, r=8, p=1)
    other = passwords.hash_password_sync("param-heslo-12345", n=2**11, r=4, p=2)
    assert passwords.verify_password_sync("param-heslo-12345", low) and passwords.verify_password_sync("param-heslo-12345", other)
    # a hash made by hand with scrypt(n=2^10, r=2, p=1) verifies, so the module did not hard-wire its own parameters
    salt = b"0123456789abcdef"
    raw = hashlib.scrypt("hand-made-15-chars".encode(), salt=salt, n=2**10, r=2, p=1, dklen=32, maxmem=2**26)
    assert passwords.verify_password_sync("hand-made-15-chars", f"scrypt${2**10}$2$1${salt.hex()}${raw.hex()}")


@pytest.mark.parametrize(
    "stored",
    [
        "", "x", "scrypt", "scrypt$1$2$3", "bcrypt$1024$8$1$aa$bb", "scrypt$abc$8$1$aa$bb", "scrypt$1024$8$1$zz$bb",
        "scrypt$1024$8$1$00$zz", "scrypt$1000$8$1$00$00", "scrypt$1024$0$1$00$00", "scrypt$1024$8$0$00$00",
        "scrypt$1024$8$1$$", "scrypt$1024$8$1$00$00$extra", f"scrypt${2**30}$8$1$00$00", "scrypt$1024$1024$1$00$00",
        "scrypt$-1024$8$1$00$00",
        f"scrypt${2**20}$32$16$00$00",  # parseable, but needs more memory than maxmem allows: must not raise
        f"scrypt${2**20}$8$1$00$00",
    ],
)
def test_malformed_hash_is_false_never_raises(stored):
    assert passwords.verify_password_sync("whatever-123456789", stored) is False


def test_none_stored_hash_is_false_and_still_does_one_scrypt(monkeypatch):
    calls = []
    real = hashlib.scrypt
    monkeypatch.setattr(passwords.hashlib, "scrypt", lambda *a, **k: calls.append(1) or real(*a, **k))
    assert passwords.verify_password_sync("whatever-123456789", None) is False
    assert len(calls) == 1


def test_malformed_hash_also_does_one_scrypt_with_default_parameters(monkeypatch):
    seen = []
    real = hashlib.scrypt
    monkeypatch.setattr(passwords.hashlib, "scrypt", lambda *a, **k: seen.append((k["n"], k["r"], k["p"])) or real(*a, **k))
    assert passwords.verify_password_sync("whatever-123456789", "garbage") is False
    assert seen == [(2**16, 8, 2)]


def test_nfc_normalisation():
    composed = "Heslo-é-123456789"
    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    stored = passwords.hash_password_sync(composed, **FAST)
    assert passwords.verify_password_sync(decomposed, stored) is True


def test_password_over_1024_bytes_is_refused_when_hashing_and_false_when_verifying():
    ok = "a" * 1024
    stored = passwords.hash_password_sync(ok, **FAST)
    assert passwords.verify_password_sync(ok, stored) is True
    with pytest.raises(passwords.PasswordTooLong):
        passwords.hash_password_sync("a" * 1025, **FAST)
    assert passwords.verify_password_sync("a" * 1025, stored) is False
    # the cap counts bytes, not characters
    with pytest.raises(passwords.PasswordTooLong):
        passwords.hash_password_sync("č" * 600, **FAST)


def test_compare_is_constant_time_function(monkeypatch):
    seen = []
    real = passwords.secrets.compare_digest
    monkeypatch.setattr(passwords.secrets, "compare_digest", lambda a, b: seen.append(1) or real(a, b))
    stored = passwords.hash_password_sync("ct-heslo-1234567890", **FAST)
    passwords.verify_password_sync("ct-heslo-1234567890", stored)
    assert seen


def test_dummy_hash_is_valid_and_never_matches(monkeypatch):
    monkeypatch.setattr(passwords, "COST", (2**10, 8, 1))
    assert passwords.dummy_hash().startswith("scrypt$1024$8$1$")
    assert passwords.verify_password_sync("", passwords.dummy_hash()) is False
    assert passwords.verify_password_sync("dummy", passwords.dummy_hash()) is False


def test_dummy_hash_at_default_cost_is_the_default_parameters():
    assert passwords.dummy_hash().startswith(f"scrypt${2**16}$8$2$")


# ---- bounded admission --------------------------------------------------------------------------------------

def _run(coro):
    return asyncio.run(coro)


def test_async_round_trip_uses_the_thread_pool():
    async def go():
        stored = await passwords.hash_password("async-heslo-1234567")
        return stored, await passwords.verify_password("async-heslo-1234567", stored), await passwords.verify_password("nope-nope-nope-1", stored)

    stored, good, bad = _run(go())
    assert stored.startswith("scrypt$") and good is True and bad is False


def test_flood_is_bounded_and_event_loop_stays_responsive():
    limiter = passwords.HashLimiter(concurrency=2, max_waiting=4)
    started, finished = [], []

    def slow():
        started.append(time.monotonic())
        time.sleep(0.4)
        finished.append(time.monotonic())
        return "done"

    async def go():
        ticks = 0
        stop = False

        async def ticker():
            nonlocal ticks
            while not stop:
                await asyncio.sleep(0.01)
                ticks += 1

        t = asyncio.create_task(ticker())
        results = await asyncio.gather(*[limiter.run(slow) for _ in range(20)], return_exceptions=True)
        stop = True
        await t
        return results, ticks

    t0 = time.monotonic()
    results, ticks = _run(go())
    ok = [r for r in results if r == "done"]
    busy = [r for r in results if isinstance(r, passwords.HashBusy)]
    assert len(ok) == 6 and len(busy) == 14  # 2 running + 4 waiting; the rest refused at once
    assert len(started) == 6
    assert time.monotonic() - t0 < 2.0  # 6 jobs / 2 workers * 0.4 s, not 20
    assert ticks >= 40  # the loop kept answering while the pool was busy


def test_refusal_is_immediate_not_after_waiting():
    limiter = passwords.HashLimiter(concurrency=1, max_waiting=0)

    async def go():
        first = asyncio.create_task(limiter.run(lambda: time.sleep(0.3)))
        await asyncio.sleep(0.05)
        t = time.monotonic()
        with pytest.raises(passwords.HashBusy):
            await limiter.run(lambda: None)
        elapsed = time.monotonic() - t
        await first
        return elapsed

    assert _run(go()) < 0.1


def test_limiter_is_reusable_across_event_loops():
    limiter = passwords.HashLimiter(concurrency=1, max_waiting=1)
    assert _run(limiter.run(lambda: 1)) == 1
    assert _run(limiter.run(lambda: 2)) == 2  # a second loop must not raise "bound to a different event loop"


def test_slot_is_released_when_the_job_raises():
    limiter = passwords.HashLimiter(concurrency=1, max_waiting=0)

    def boom():
        raise RuntimeError("x")

    async def go():
        with pytest.raises(RuntimeError):
            await limiter.run(boom)
        return await limiter.run(lambda: "again")

    assert _run(go()) == "again"


def test_default_concurrency_is_two_and_queue_four():
    assert passwords.limiter.concurrency == 2 and passwords.limiter.max_waiting == 4
