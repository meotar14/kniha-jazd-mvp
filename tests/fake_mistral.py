"""A fake Mistral for the 0.9.0 scan tests: an httpx.MockTransport handler with canned JSON. Invented values only.
No network: tests replace app.receipts.make_client with `client_factory(fake)`."""
import asyncio
import json
import re

import httpx

KEY = "test-key-0123456789abcdef"
PDF = b"%PDF-1.4\n%synthetic test file\n"
JPEG = b"\xff\xd8\xff\xe0" + b"synthetic" * 10
PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic" * 10
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"synthetic" * 10
SAMPLES = {"application/pdf": PDF, "image/jpeg": JPEG, "image/png": PNG, "image/webp": WEBP}

RECEIPT = {"date_text": "05.03.2026", "quantity_text": "27,19", "quantity_unit": "l", "unit_price_text": "1,659",
           "total_text": "45,11", "discount_text": None, "paid_text": None, "currency": "EUR", "country_printed": None, "city": "Testovice", "fuel_type": "Diesel"}
PAGE_TEXT = "# Testovice\n05.03.2026\nDiesel 27,19 l\nCena 1,659 EUR/l\nSpolu 45,11 EUR"


def receipt(**kw):
    return dict(RECEIPT, **kw)


def chat_body(receipts, non_fuel=0, chunks=False):
    content = json.dumps({"receipts": receipts, "non_fuel_count": non_fuel})
    if chunks:
        content = [{"type": "thinking", "thinking": [{"type": "text", "text": "hmm"}]}, {"type": "text", "text": content}]
    return {"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


def ocr_body(pages):
    return {"pages": [{"index": i, "markdown": md} for i, md in enumerate(pages)], "model": "x", "usage_info": {"pages_processed": len(pages)}}


class Fake:
    """pages: list of (markdown, receipts, non_fuel). Per-call overrides: ocr (Response | callable | None),
    chat[page_index] (Response | callable | None). delay: seconds each upstream call waits (asyncio.sleep)."""

    def __init__(self, pages=None, ocr=None, chat=None, delay=0.0):
        self.pages = pages if pages is not None else [(PAGE_TEXT, [RECEIPT], 0)]
        self.ocr, self.chat, self.delay = ocr, chat or {}, delay
        self.calls = []                        # (path, json body, headers)

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.calls.append((request.url.host, request.url.path, body, dict(request.headers)))
        if self.delay:
            await asyncio.sleep(self.delay)
        if request.url.path == "/v1/ocr":
            if self.ocr is not None:
                return self.ocr(request) if callable(self.ocr) else self.ocr
            return httpx.Response(200, json=ocr_body([p[0] for p in self.pages]))
        assert request.url.path == "/v1/chat/completions", request.url.path
        user = body["messages"][1]["content"]
        for index, (markdown, receipts, non_fuel) in enumerate(self.pages):
            if re.sub("(?i)ocr_text", "OCR-TEXT", markdown[:20000]) in user:
                override = self.chat.get(index)
                if override is not None:
                    return override(request) if callable(override) else override
                return httpx.Response(200, json=chat_body(receipts, non_fuel))
        return httpx.Response(200, json=chat_body([], 0))

    def paths(self):
        return [c[1] for c in self.calls]

    def chat_calls(self):
        return [c for c in self.calls if c[1] == "/v1/chat/completions"]


def client_factory(fake):
    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake))
