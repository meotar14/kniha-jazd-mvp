"""Characterization of the trip generator. It is seeded (Random(year*100 + month + vehicle_id)), so exact values are asserted."""
from datetime import date

from app import models

# Golden for seed fixture: plan 2026-03, 10000..10600 km, no private km. Recorded on Python 3.12 at v0.5.31.
GOLDEN_TRIPS = [
    ("2026-03-03", 82.6, "Customer Gamma"),
    ("2026-03-09", 19.1, "Customer Alpha"),
    ("2026-03-10", 18.7, "Customer Alpha"),
    ("2026-03-12", 105.5, "Customer Delta"),
    ("2026-03-13", 22.2, "Customer Alpha"),
    ("2026-03-17", 88.2, "Customer Gamma"),
    ("2026-03-19", 127.1, "Customer Delta"),
    ("2026-03-26", 18.9, "Customer Alpha"),
    ("2026-03-30", 70.3, "Customer Gamma"),
    ("2026-03-31", 47.4, "Customer Beta"),
]


def _trips(client, plan_id):
    return client.get(f"/month-plans/{plan_id}/trips").json()


def test_generate_golden_trips(client, seed, db):
    r = client.post(f"/month-plans/{seed['plan_id']}/generate")
    assert r.status_code == 200
    body = r.json()
    assert body["generated_trips"] == 10
    assert body["generated_km"] == 600.0
    assert body["target_km"] == 600
    assert body["hidden_private_km"] == 0.0
    names = {c.id: c.name for c in db.query(models.Customer).all()}
    got = [(t["trip_date"], t["distance_km"], names[t["customer_id"]]) for t in _trips(client, seed["plan_id"])]
    assert got == GOLDEN_TRIPS


def test_generate_invariants(client, seed, db):
    client.post(f"/month-plans/{seed['plan_id']}/generate")
    customers = {c.id: c for c in db.query(models.Customer).all()}
    holidays = {h.holiday_date for h in db.query(models.Holiday).all()}
    trips = _trips(client, seed["plan_id"])
    assert round(sum(t["distance_km"] for t in trips), 1) == 600.0
    for t in trips:
        d = date.fromisoformat(t["trip_date"])
        assert (d.year, d.month) == (2026, 3)
        assert d.weekday() < 5 and d not in holidays
        roundtrip = customers[t["customer_id"]].distance_from_base_km * 2
        assert roundtrip * 0.8 - 0.05 <= t["distance_km"] <= roundtrip * 1.2 + 0.05
        assert t["generated"] is True and t["is_private"] is False


def test_generate_is_deterministic_and_add_only(client, seed):
    client.post(f"/month-plans/{seed['plan_id']}/generate")
    first = _trips(client, seed["plan_id"])
    again = client.post(f"/month-plans/{seed['plan_id']}/generate")
    assert again.json()["generated_trips"] == 0
    assert _trips(client, seed["plan_id"]) == first


def test_generate_with_private_km(client, seed):
    r = client.post(f"/month-plans/{seed['plan_id']}/generate", json={"private_km_enabled": True, "private_km_ratio_percent": 10.0})
    assert r.status_code == 200
    body = r.json()
    trips = _trips(client, seed["plan_id"])
    private = [t for t in trips if t["is_private"]]
    service = [t for t in trips if not t["is_private"]]
    assert private and service
    assert body["hidden_private_km"] == round(sum(t["distance_km"] for t in private), 1)
    assert abs(body["hidden_private_km"] - 60.0) <= 0.2
    assert abs(sum(t["distance_km"] for t in service) - 540.0) <= 0.2
    # One private row per service row (this is why private km roughly doubles the xlsx row count).
    assert len(private) == len(service)


class _BoundedRandom(__import__("random").Random):
    """Fails fast instead of looping forever: the old generator spins on rng.choice when a trip adds 0 km."""

    calls = 0

    def choice(self, seq):
        type(self).calls += 1
        if type(self).calls > 5000:
            raise RuntimeError("generator loop did not terminate (more than 5000 picks)")
        return super().choice(seq)


def _tiny_customer(db, name="Customer Tiny", km=0.02):
    c = models.Customer(name=name, address=f"{name} Street 1, Testville", distance_from_base_km=km)
    db.add(c)
    db.commit()
    return c.id


def test_b4_customer_with_zero_km_roundtrip_is_not_eligible_and_generation_ends(client, seed, db, monkeypatch):
    """B4: 0.02 km one way rounds to a 0.0 km round trip; as the only eligible customer it used to loop forever."""
    from app import generator

    for cid in seed["customer_ids"]:
        db.get(models.Customer, cid).active_for_generation = False
    tiny = _tiny_customer(db)
    _BoundedRandom.calls = 0
    monkeypatch.setattr(generator, "Random", _BoundedRandom)
    r = client.post(f"/month-plans/{seed['plan_id']}/generate")
    assert r.status_code == 200, r.text
    assert r.json()["generated_trips"] == 0
    assert db.query(models.Trip).filter(models.Trip.customer_id == tiny).count() == 0


def test_b4_zero_km_customer_among_normal_ones_never_gets_a_zero_km_trip(client, seed, db, monkeypatch):
    from app import generator

    tiny = _tiny_customer(db)
    _BoundedRandom.calls = 0
    monkeypatch.setattr(generator, "Random", _BoundedRandom)
    r = client.post(f"/month-plans/{seed['plan_id']}/generate")
    assert r.status_code == 200, r.text
    db.expire_all()
    trips = db.query(models.Trip).filter(models.Trip.month_plan_id == seed["plan_id"]).all()
    assert trips and all(t.distance_km > 0 for t in trips)
    assert all(t.customer_id != tiny for t in trips)


def test_generate_warns_when_month_total_is_over_the_target_and_changes_nothing(client, seed, db):
    from helpers import add_manual_trips

    add_manual_trips(client, seed["plan_id"], 70, km=10.0)  # 700 km, target 600
    before = _trips(client, seed["plan_id"])
    r = client.post(f"/month-plans/{seed['plan_id']}/generate")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["generated_trips"] == 0
    assert body["warning"] and "700" in body["warning"] and "600" in body["warning"] and "viac" in body["warning"]
    assert "zmaz" not in body["warning"].lower() and "znova" not in body["warning"].lower()  # no delete-and-regenerate advice
    assert _trips(client, seed["plan_id"]) == before


def test_generate_warns_when_month_total_stays_under_the_target(client, seed, db):
    from helpers import add_manual_trips

    for cid in seed["customer_ids"]:
        db.get(models.Customer, cid).active_for_generation = False
    db.commit()
    add_manual_trips(client, seed["plan_id"], 5, km=10.0)  # 50 km, nothing can be generated
    r = client.post(f"/month-plans/{seed['plan_id']}/generate")
    body = r.json()
    assert body["generated_trips"] == 0
    assert body["warning"] and "50" in body["warning"] and "600" in body["warning"] and "menej" in body["warning"]


def test_generate_without_km_difference_has_no_km_warning(client, seed):
    # the seed has no refuels, so the existing fuel warning may be present; the km warning must not be
    warning = client.post(f"/month-plans/{seed['plan_id']}/generate").json()["warning"] or ""
    assert "Spolu km" not in warning


def test_generate_keeps_the_fuel_warning_next_to_the_km_warning(client, seed, db):
    from helpers import add_manual_trips

    add_manual_trips(client, seed["plan_id"], 70, km=10.0)
    client.post("/refuels", json={"month_plan_id": seed["plan_id"], "refuel_date": "2026-03-10", "liters": 500.0})
    w = client.post(f"/month-plans/{seed['plan_id']}/generate").json()["warning"]
    assert "spotrebou" in w and "viac" in w


def test_cr1_b2_a_difference_of_0_2_km_does_not_warn_but_1_0_km_does(client, seed, db):
    from helpers import add_manual_trips

    add_manual_trips(client, seed["plan_id"], 60, km=10.0)  # exactly the 600 km plan
    r = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-03", "start_address": "Test Start", "end_address": "Test End", "distance_km": 0.2})
    assert r.status_code == 200, r.text
    warning = client.post(f"/month-plans/{seed['plan_id']}/generate").json()["warning"] or ""
    assert "Spolu km" not in warning  # 600.2 vs 600: inside the generator's own tolerance
    r = client.post("/trips", json={"month_plan_id": seed["plan_id"], "trip_date": "2026-03-04", "start_address": "Test Start", "end_address": "Test End", "distance_km": 0.8})
    warning = client.post(f"/month-plans/{seed['plan_id']}/generate").json()["warning"] or ""
    assert "Spolu km" in warning and "viac o 1\u00a0km" in warning, warning
    assert "plán na mesiac: 600\u00a0km" in warning, warning  # Slovak text with diacritics
    from app.main import _num_sk

    assert [_num_sk(612.4), _num_sk(700.0), _num_sk(0.25)] == ["612,4", "700", "0,25"]
