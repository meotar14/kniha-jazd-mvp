import io
import json
import os
from pathlib import Path
from datetime import date

from openpyxl import load_workbook

from app import models


def add_manual_trips(client, plan_id: int, count: int, km: float = 10.0, year: int = 2026, month: int = 3) -> None:
    """Create `count` manual service trips through the API, spread over days 1..28 of the month."""
    for i in range(count):
        day = (i % 28) + 1
        r = client.post(
            "/trips",
            json={
                "month_plan_id": plan_id,
                "trip_date": date(year, month, day).isoformat(),
                "start_address": "Test Base Street 1, Testville",
                "end_address": f"Test Destination {i + 1}, Testville",
                "distance_km": km,
                "note": f"Test trip {i + 1}",
            },
        )
        assert r.status_code == 200, r.text


def load_xlsx(response):
    return load_workbook(io.BytesIO(response.content))


def table_counts(db) -> dict[str, int]:
    db.expire_all()
    return {
        "settings": db.query(models.AppSettings).count(),
        "drivers": db.query(models.Driver).count(),
        "vehicles": db.query(models.Vehicle).count(),
        "customers": db.query(models.Customer).count(),
        "month_plans": db.query(models.MonthPlan).count(),
        "trips": db.query(models.Trip).count(),
        "refuels": db.query(models.Refuel).count(),
        "holidays": db.query(models.Holiday).count(),
    }


def backup_file(payload: dict, name: str = "backup.json"):
    return {"file": (name, json.dumps(payload).encode("utf-8"), "application/json")}


GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def dump_workbook(wb) -> dict:
    """Every sheet: title -> {"cells": {coord: value (non-empty only)}, "merged": sorted ranges}. Used for golden comparison."""
    out = {}
    for ws in wb.worksheets:
        cells = {c.coordinate: c.value for row in ws.iter_rows() for c in row if c.value is not None}
        out[ws.title] = {"cells": cells, "merged": sorted(str(r) for r in ws.merged_cells.ranges)}
    return out


def assert_matches_golden(name: str, data: dict) -> None:
    """Compare with tests/golden/<name>.json. KJ_WRITE_GOLDEN=1 (re)writes the file; only do that on code you trust."""
    path = GOLDEN_DIR / f"{name}.json"
    text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    if os.environ.get("KJ_WRITE_GOLDEN") == "1":
        GOLDEN_DIR.mkdir(exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
        return
    assert json.loads(path.read_text(encoding="utf-8")) == json.loads(text), f"workbook differs from golden {path.name}"
