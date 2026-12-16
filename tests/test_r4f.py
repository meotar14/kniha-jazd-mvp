"""0.9.0 round 4f: no scan residue in process memory after the request (F1 cyclic garbage, F2 `re` cache). Invented strings only."""
import base64
import gc
import re

import pytest

from app import receipts
from app import receipts  # noqa: F401
from fake_mistral import Fake, PAGE_TEXT, RECEIPT, KEY  # noqa: F401
from test_scan_route import post, scan_on  # noqa: F401

MARKER = b"ZQXVUNIQUEMARKER4F0123456789ab"            # 30 bytes: base64 aligns when it starts at a multiple of 3
assert len(MARKER) % 3 == 0
B64 = base64.b64encode(MARKER)
IMAGE = b"\xff\xd8\xff\xe0" + b"__" + MARKER + b"synthetic" * 10     # the marker starts at offset 6
NEEDLES = (MARKER, B64, MARKER.decode(), B64.decode())
CITY = "Zqxvcity4fmarker"


class _Sink:
    def append(self, _):          # the fake must not keep the request bodies itself
        pass


class QuietFake(Fake):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.calls = _Sink()


def _residue(own):
    """Containers (tracked by gc) that still point at a str/bytes with the marker, apart from the objects the test owns."""
    needles = NEEDLES
    found = []
    for obj in gc.get_objects():
        if id(obj) in own:
            continue
        for ref in gc.get_referents(obj):
            if id(ref) in own:
                continue
            if isinstance(ref, (bytes, str)) and any(type(n) is type(ref) and n in ref for n in needles):
                found.append(type(obj).__name__)
    return found


def test_f1_no_receipt_bytes_stay_reachable_after_a_scan_without_a_garbage_collection(client, scan_on):
    scan_on(QuietFake([(PAGE_TEXT, [RECEIPT], 0)]))
    own = {id(IMAGE), id(NEEDLES)} | {id(n) for n in NEEDLES}
    gc.collect()
    gc.disable()
    try:
        r = post(client, IMAGE, "image/jpeg")
        assert r.status_code == 200
        del r
        left = _residue(own | {id(globals())})
    finally:
        gc.enable()
    assert left == []


def test_f2_the_re_cache_holds_no_pattern_built_from_the_receipt(client, scan_on):
    scan_on(QuietFake([(CITY + "\n" + PAGE_TEXT, [dict(RECEIPT, city=CITY)], 0)]))
    assert post(client, IMAGE, "image/jpeg").status_code == 200
    cache = getattr(re, "_cache", {})
    assert [k for k in list(cache) if CITY.lower() in repr(k).lower()] == []


# ---- round 4g: the cleanup runs only after a slot was taken (a refused request must not stop the event loop)
import asyncio  # noqa: E402

from test_scan_route import _scope  # noqa: E402
from app.main import app  # noqa: E402
from fake_mistral import PDF  # noqa: E402


@pytest.fixture
def spy(monkeypatch):
    calls = []
    real_collect, real_purge = gc.collect, re.purge
    monkeypatch.setattr(gc, "collect", lambda *a: calls.append("gc") or real_collect(*a))
    monkeypatch.setattr(re, "purge", lambda: calls.append("purge") or real_purge())
    return calls


class _NoSlot:
    def reset(self):
        pass

    def slot(self):
        raise receipts.Busy()


class _QueuedForever:
    def reset(self):
        pass

    def slot(self):
        return self

    async def __aenter__(self):
        await asyncio.sleep(30)

    async def __aexit__(self, *a):
        return False


def _forgot_once(spy):
    assert spy.count("gc") == 1 and spy.count("purge") == 1, spy


def test_g_scan_switched_off_does_not_forget(client, spy):
    assert post(client, IMAGE, "image/jpeg").status_code == 404
    assert spy == []


def test_g_wrong_type_and_declared_size_do_not_forget(client, scan_on, spy):
    scan_on(QuietFake(), scan_max_bytes=100)
    assert post(client, b"x", "text/plain").status_code == 415
    assert post(client, IMAGE + b"y" * 200, "image/jpeg").status_code == 413
    assert spy == []


def test_g_busy_without_a_slot_does_not_forget(client, scan_on, spy, monkeypatch):
    scan_on(QuietFake())
    monkeypatch.setattr(receipts, "admission", _NoSlot())
    assert post(client, IMAGE, "image/jpeg").status_code == 429
    assert spy == []


def test_g_429_after_a_queue_wait_that_timed_out_does_not_forget(client, scan_on, spy, monkeypatch):
    scan_on(QuietFake())
    monkeypatch.setattr(receipts, "admission", _QueuedForever())
    monkeypatch.setattr(receipts, "DEADLINE_SECONDS", 0.1)
    assert post(client, IMAGE, "image/jpeg").status_code == 429
    assert spy == []


def test_g_good_scan_forgets_once(client, scan_on, spy):
    scan_on(QuietFake())
    assert post(client, IMAGE, "image/jpeg").status_code == 200
    _forgot_once(spy)


def test_g_bad_magic_bytes_after_the_body_was_read_forget_once(client, scan_on, spy):
    scan_on(QuietFake())
    assert post(client, b"plain text, no magic", "image/jpeg").status_code == 415
    _forgot_once(spy)


def test_g_deadline_504_forgets_once(client, scan_on, spy, monkeypatch):
    monkeypatch.setattr(receipts, "DEADLINE_SECONDS", 0.2)
    scan_on(QuietFake(delay=2.0))
    assert post(client, IMAGE, "image/jpeg").status_code == 504
    _forgot_once(spy)


def test_g_an_internal_exception_502_forgets_once(client, scan_on, spy, monkeypatch):
    scan_on(QuietFake())

    async def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(receipts, "_scan", boom)
    assert post(client, IMAGE, "image/jpeg").status_code == 502
    _forgot_once(spy)


def test_g_client_gone_499_forgets_once(client, scan_on, spy):
    scan_on(QuietFake())
    sent, state = [], {"i": 0}

    async def receive():
        state["i"] += 1
        if state["i"] == 1:
            return {"type": "http.request", "body": PDF, "more_body": True}
        return {"type": "http.disconnect"}

    async def send(m):
        sent.append(m)
    scope = _scope()
    asyncio.run(app(scope, receive, send))
    assert sent and sent[0]["status"] == 499
    _forgot_once(spy)


# ---- round 8: the page memos live for ONE request
def test_r8_every_page_memo_store_is_empty_after_a_scan_and_after_a_failing_scan(client, scan_on, monkeypatch):
    receipts.countries_in_text("warm up 1")
    receipts._line_amounts("Cena 5,00 EUR")
    assert receipts._MEMO_STORES and any(len(s) for s in receipts._MEMO_STORES)
    scan_on(QuietFake([(PAGE_TEXT + "\nZľava -1,00\n", [dict(RECEIPT, discount_text="-1,00")], 0)]))
    assert post(client, IMAGE, "image/jpeg").status_code == 200
    assert [len(s) for s in receipts._MEMO_STORES] == [0] * len(receipts._MEMO_STORES)
    receipts._line_amounts("Cena 6,00 EUR")

    async def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(receipts, "_scan", boom)
    assert post(client, IMAGE, "image/jpeg").status_code == 502
    assert [len(s) for s in receipts._MEMO_STORES] == [0] * len(receipts._MEMO_STORES)
