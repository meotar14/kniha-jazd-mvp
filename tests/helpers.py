import io
import json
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
