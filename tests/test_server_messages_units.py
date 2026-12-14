"""Server messages that the page shows keep a number and its unit together with a no-break space (U+00A0).
The generation warning is only part of the JSON response (not stored, not exported); the tank message is only an HTTP error."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"


def test_server_texts_have_no_plain_space_between_a_number_and_a_unit():
    for name in ("main.py", "generator.py", "fuel.py", "backup.py", "exports.py"):
        lines = [ln for ln in (APP / name).read_text(encoding="utf-8").split("\n") if not ln.strip().startswith("#")]
        text = "\n".join(lines)
        assert not re.findall(r'\} (?:km|l|€|%)(?![\wá-žÁ-Ž])', text), name      # f"{value} km"
        assert not re.findall(r'"[^"\n]*\d (?:km|l|€|%)(?![\wá-žÁ-Ž])', text), name  # "... 10 l ..." inside a string


def test_tank_capacity_message_uses_a_no_break_space(client, seed):
    vehicle_id = seed["vehicle_id"]
    r = client.post("/refuels", json={"vehicle_id": vehicle_id, "refuel_date": "2026-03-05", "liters": 999})
    assert r.status_code == 400
    assert r.json()["detail"] == "Natankované litre presahujú kapacitu nádrže (50 l)"


def test_generation_warning_uses_no_break_spaces(client, seed):
    plan_id = seed["plan_id"]
    client.post("/refuels", json={"month_plan_id": plan_id, "refuel_date": "2026-03-05", "liters": 49})
    r = client.post(f"/month-plans/{plan_id}/generate", json={})
    assert r.status_code == 200, r.text
    warning = r.json()["warning"] or ""
    assert "väčší ako 10\u00a0l." in warning
