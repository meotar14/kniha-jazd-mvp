"""0.9.0 integration: a small stdlib fake server for the real page (helper of test_ui_integrate090_dom.py, holds no tests).
It serves app/static/index.html and canned JSON for what the page asks at start, plus POST /refuels/scan with canned answers
(chosen with GET /__ctl?scenario=NAME or ?scan=off). Nothing leaves 127.0.0.1; the receipts are drawn here, no real receipt."""
import json
import struct
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

INDEX = Path(__file__).resolve().parents[1] / "app" / "static" / "index.html"


def receipt_png(seed: int = 0, width: int = 320, height: int = 520) -> bytes:
    """A drawn receipt: light paper, dark text-like bars, a header block; seed changes the bar pattern (RGB PNG, stdlib only)."""
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            paper = (250, 248, 240)
            if x < 6 or x >= width - 6:
                pixel = (225, 222, 212)
            elif 20 <= y < 56 and 60 <= x < width - 60:
                pixel = (40, 40, 48)
            elif y >= 80 and (y // 14) % 2 == 0 and y < height - 40:
                bar = 30 + ((y // 14 * 37 + seed * 53) % 120)
                pixel = (50, 50, 58) if 20 <= x < 20 + bar + 100 and x < width - 20 else paper
            else:
                pixel = paper
            row.extend(pixel)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def draft(page=1, index=1, date="2026-12-03", liters=41.23, total=69.4, city="Bratislava", foreign=None, marks=None, reasons=None, warnings=None, seen=None, duplicate=None):
    base_marks = {"date": "ok", "liters": "ok", "unit_price": "ok", "total": "ok", "country": "ok"}
    base_marks.update(marks or {})
    for key, value in (("date", date), ("liters", liters), ("total", total)):
        if value is None:
            base_marks[key] = "missing"
    base_seen = {"date_text": "3.12.2026" if date else None, "quantity_text": f"{liters:.2f} l".replace(".", ",") if liters else None,
                 "unit_price_text": "1,683", "total_text": f"{total:.2f}".replace(".", ",") if total else None, "currency": "EUR", "fuel_type": "Diesel", "country_printed": "SK"}
    base_seen.update(seen or {})
    return {"page": page, "index": index, "fields": {"refuel_date": date, "liters": liters, "total_price_eur": total, "location_city": city, "is_foreign": foreign},
            "seen": base_seen, "marks": base_marks, "reasons": reasons or {}, "warnings": warnings or [], "possible_duplicate": duplicate}


def scenario(name: str) -> dict:
    if name == "one":
        return {"drafts": [draft()], "non_fuel_skipped": 0, "pages": 1, "page_errors": []}
    if name == "seven":
        rows = [draft(1, 1, "2026-12-03", 41.23, 69.4, "Bratislava"), draft(1, 2, "2026-12-05", 38.5, 64.8, "Trnava"),
                draft(2, 1, "2026-12-07", 22.1, 37.2, "Nitra", foreign=True, seen={"country_printed": "AT"}),
                draft(2, 2, None, 45.0, 75.6, "Žilina"), draft(3, 1, "2026-12-10", 30.0, 50.5, "Košice"),
                draft(3, 2, "2026-12-11", 12.4, 20.9, None), draft(3, 3, "2026-12-12", 50.0, 84.0, "Prešov")]
        return {"drafts": rows, "non_fuel_skipped": 2, "pages": 3, "page_errors": []}
    if name == "marks":
        rows = [draft(1, 1, "2026-12-03", 41.23, 69.4, "Bratislava",
                      marks={"date": "check", "liters": "check", "total": "ok", "country": "check"}, foreign=True,
                      reasons={"date": "Dátum je nejednoznačný.", "liters": "Litre × cena sa nerovnajú sume.", "country": "Vytlačená krajina nie je SK."},
                      warnings=[{"code": "arithmetic_mismatch", "text": "Litre × cena za liter sa nerovnajú sume, skontroluj bloček."}]),
                draft(1, 2, None, 40.0, None, "Trnava", warnings=[{"code": "date_invalid", "text": "Dátum na bločku sa nepodarilo prečítať."}]),
                draft(2, 1, "2026-12-09", 33.3, 55.9, "Nitra", duplicate={"refuel_id": 12, "month_plan_id": 7})]
        return {"drafts": rows, "non_fuel_skipped": 0, "pages": 2, "page_errors": []}
    if name == "cut":   # 0.9.2 round 2: every field fine, only the server warning of a page with a cut text
        return {"drafts": [draft(1, 1, warnings=[{"code": "page_text_cut", "text": "Text strany bol príliš dlhý, časť sa nečítala."}])], "non_fuel_skipped": 0, "pages": 1, "page_errors": []}
    if name == "slip":   # 0.9.2 round 3: an amber total with the terminal-slip duplicate warning and one ordinary warning
        return {"drafts": [draft(1, 1, total=69.4, marks={"total": "check"}, reasons={"total": "Možný duplikát potvrdenky z terminálu."},
                                 warnings=[{"code": "slip_duplicate", "text": "Možný duplikát potvrdenky z terminálu (rovnaká suma, bez litrov), skontroluj ho."},
                                           {"code": "arithmetic_mismatch", "text": "Litre × cena za liter sa nerovnajú sume, skontroluj bloček."}])], "non_fuel_skipped": 0, "pages": 1, "page_errors": []}
    if name == "plain093":   # 0.9.3: the draft the REAL backend makes of a plain receipt whose reply still names the VAT as a discount
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from datetime import date as _date

        from app import receipts as _R
        page = ("Dátum: 03.12.2026\nDiesel 50.000 L 1.800 Eur/L 23% 90.00 EUR\nCena celkom: 90.00 EUR\nDPH  Základ  Daň  Obrat\n"
                "23% 73.17 16.83 EUR 90.00 EUR\nRekapitulácia\nSpolu: 73.17 16.83 EUR 90.00 EUR\nIČ DPH SK2020123456\n")
        raw = {"date_text": "03.12.2026", "quantity_text": "50.000", "quantity_unit": "l", "unit_price_text": "1.800", "total_text": "90.00",
               "discount_text": "16.83", "paid_text": "90.00", "currency": "EUR", "country_printed": None, "city": "Bratislava", "fuel_type": "Diesel"}
        d = _R.interpret_receipt(raw, page, _date(2026, 12, 15))
        return {"drafts": [dict(d, page=1, index=1, possible_duplicate=None)], "non_fuel_skipped": 0, "pages": 1, "page_errors": []}
    if name == "baddate":
        return {"drafts": [draft(1, 1, "2026-02-31", 41.23, 69.4, "Bratislava")], "non_fuel_skipped": 0, "pages": 1, "page_errors": []}
    if name == "nodate":
        return {"drafts": [draft(1, 1, None, 41.23, 69.4, "Bratislava"), draft(1, 2, "2026-12-05", 38.5, 64.8, "Trnava")], "non_fuel_skipped": 0, "pages": 1, "page_errors": []}
    raise KeyError(name)


class State:
    def __init__(self):
        self.scenario = "one"
        self.scan_on = True
        self.saved = []
        self.scan_calls = 0
        self.delay = 0.0
        self.refuse = 0
        self.scanfail = 0
        self.writes = []


def make_handler(state: State):
    plan = {"id": 7, "vehicle_id": 1, "vehicle_plate_number": "BA123AB", "vehicle_model": "Škoda Octavia", "driver_id": 1, "driver_name": "Ján Testovací", "year": 2026, "month": 12,
            "month_name": "december", "month_km": 0, "base_address": "Hlavná 1, Bratislava", "start_odometer_km": 100000, "end_odometer_km": None, "private_km_enabled": False,
            "private_km_ratio_percent": 10.0, "hidden_private_km": 0, "service_target_km": 0}
    vehicle = {"id": 1, "plate_number": "BA123AB", "model": "Škoda Octavia", "expected_consumption_l_per_100km": 5.5, "tank_capacity_l": 50.0, "default_driver_id": 1,
               "default_driver_name": "Ján Testovací", "use_custom_customer_catalog": False}
    gets = {"/meta": {"version": "0.9.0", "contacts": ["test"]}, "/settings": {"company_name": "Test s.r.o.", "company_ico": "", "company_base_address": "", "company_logo_url": ""},
            "/vehicles": [vehicle], "/drivers": [{"id": 1, "full_name": "Ján Testovací", "license_number": "AB123456"}], "/customers": [], "/month-plans": [plan],
            "/holidays": [], "/vehicles/consumption-summary": [], "/trips": [], "/month-plans/7/refuels": [{"id": 1, "month_plan_id": 7, "refuel_date": "2026-12-02", "liters": 30.0, "odometer_km": 100200, "total_price_eur": 50.0, "location_city": "Trnava", "is_foreign": False}], "/month-plans/7/trips": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, payload, status=200):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def session(self):
            return {"name": "tester", "display_name": "Tester", "role": "admin", "emergency": False, "must_change_password": False,
                    "features": {"scan": True, "scan_host": "api.mistral.ai"} if state.scan_on else {"scan": False}}

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/ui", "/ui/", "/"):
                body = INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif url.path == "/auth/session":
                self.send_json(self.session())
            elif url.path == "/__ctl":
                query = parse_qs(url.query)
                if "scenario" in query:
                    state.scenario = query["scenario"][0]
                if "scan" in query:
                    state.scan_on = query["scan"][0] != "off"
                if "scanfail" in query:
                    state.scanfail = int(query["scanfail"][0])
                if "refuse" in query:
                    state.refuse = int(query["refuse"][0])
                if "delay" in query:
                    state.delay = float(query["delay"][0])
                self.send_json({"ok": True, "scenario": state.scenario, "scan_on": state.scan_on, "scan_calls": state.scan_calls, "saved": len(state.saved), "saved_bodies": state.saved, "writes": state.writes})
            elif url.path in gets:
                self.send_json(gets[url.path])
            else:
                self.send_json([])

        def do_POST(self):
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            if url.path == "/refuels/scan":
                state.scan_calls += 1
                if state.delay:
                    import time
                    time.sleep(state.delay)
                if state.scanfail == 429:
                    body = json.dumps({"detail": "Čítanie je práve zaneprázdnené, skús to o chvíľu.", "retry_after": 2, "busy": True}).encode("utf-8")
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Retry-After", "2")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif not state.scan_on:
                    self.send_json({"detail": "Čítanie bločkov nie je zapnuté."}, 404)
                else:
                    self.send_json(scenario(state.scenario))
            elif url.path == "/refuels" and state.refuse:
                self.send_json({"detail": "Mesačný plán sa nenašiel."}, state.refuse)
            elif url.path == "/refuels":
                data = json.loads(body or b"{}")
                data["id"] = 100 + len(state.saved)
                data["month_plan_id"] = 7
                state.saved.append(data)
                self.send_json(data, 201)
            else:
                try:
                    data = json.loads(body or b"{}")
                except ValueError:
                    data = {}
                state.writes.append({"method": "POST", "path": url.path, "body": data})
                self.send_json({"id": 5, **data}, 201)

        def do_PUT(self):
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            try:
                data = json.loads(body or b"{}")
            except ValueError:
                data = {}
            state.writes.append({"method": self.command, "path": url.path, "body": data})
            self.send_json({"id": 5, "month_plan_id": 7, **data})

        do_PATCH = do_PUT

    return Handler


class FakeServer:
    def __init__(self):
        self.state = State()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.state))
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"
