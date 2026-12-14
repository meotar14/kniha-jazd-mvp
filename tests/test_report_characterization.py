"""Characterization of the monthly report (JSON and CSV) that the Mesačný sprievodca summary reads. The backend is unchanged by that
interface; these values pin what the summary shows (private km are part of the total, the target comes from the odometer range)."""
import csv
import io

from helpers import add_manual_trips


def _report(client, plan_id):
    return client.get(f"/month-plans/{plan_id}/report").json()


def test_report_json_values_for_manual_trips(client, seed):
    add_manual_trips(client, seed["plan_id"], 3, km=12.5)
    report = _report(client, seed["plan_id"])
    assert report["recorded_service_km"] == 37.5 and report["hidden_private_km"] == 0 and report["total_km"] == 37.5
    assert report["trips_count"] == 3
    assert report["target_km"] == seed_target(client, seed["plan_id"])


def seed_target(client, plan_id):
    plan = next(p for p in client.get("/month-plans").json() if p["id"] == plan_id)
    return plan["end_odometer_km"] - plan["start_odometer_km"]


def test_report_total_includes_private_km_and_matches_the_csv(client, seed):
    add_manual_trips(client, seed["plan_id"], 2, km=10.0)
    client.post(f"/month-plans/{seed['plan_id']}/generate", json={"private_km_enabled": True, "private_km_ratio_percent": 10.0})
    report = _report(client, seed["plan_id"])
    assert report["hidden_private_km"] > 0
    assert report["total_km"] == round(report["recorded_service_km"] + report["hidden_private_km"], 1)
    rows = list(csv.reader(io.StringIO(client.get(f"/month-plans/{seed['plan_id']}/report.csv").text)))
    header, values = rows[0], rows[1]
    assert header == ["month_plan_id", "target_km", "service_target_km", "recorded_service_km", "hidden_private_km", "total_km", "refueled_l",
                      "estimated_fuel_l", "fuel_difference_l", "average_consumption_l_per_100km"]
    row = dict(zip(header, values))
    assert float(row["total_km"]) == report["total_km"] and float(row["hidden_private_km"]) == report["hidden_private_km"]
    assert float(row["target_km"]) == report["target_km"] and float(row["recorded_service_km"]) == report["recorded_service_km"]


def test_unknown_end_odometer_is_stored_as_the_start_value(client, seed):
    """The fact the interface has to live with: a plan saved without an end odometer reports a 0 km target."""
    plans = client.get("/month-plans").json()
    plan = next(p for p in plans if p["id"] == seed["plan_id"])
    payload = {"vehicle_id": plan["vehicle_id"], "driver_id": plan["driver_id"], "year": 2027, "month": 4, "base_address": "Test Base Street 1, Testville",
               "start_odometer_km": 5000, "end_odometer_km": None, "private_km_enabled": False, "private_km_ratio_percent": 10.0}
    created = client.post("/month-plans", json=payload)
    assert created.status_code == 200, created.text
    stored = next(p for p in client.get("/month-plans").json() if p["id"] == created.json()["id"])
    assert stored["end_odometer_km"] == stored["start_odometer_km"] == 5000
    assert _report(client, created.json()["id"])["target_km"] == 0
