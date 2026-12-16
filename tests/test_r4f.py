"""0.9.0 round 4f: no scan residue in process memory after the request (F1 cyclic garbage, F2 `re` cache). Invented strings only."""
import base64
import gc
import re

import pytest

from app import receipts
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


def test_f1_f2_the_scan_forgets_once_per_request(client, scan_on, monkeypatch):
    scan_on(QuietFake())
    calls = []
    real_collect, real_purge = gc.collect, re.purge
    monkeypatch.setattr(gc, "collect", lambda *a: calls.append("gc") or real_collect(*a))
    monkeypatch.setattr(re, "purge", lambda: calls.append("purge") or real_purge())
    assert post(client, IMAGE, "image/jpeg").status_code == 200
    assert calls.count("gc") == 1 and calls.count("purge") == 1
    calls.clear()
    assert post(client, b"not an image", "image/jpeg").status_code == 415            # a refused scan forgets too
    assert calls.count("gc") == 1 and calls.count("purge") == 1
