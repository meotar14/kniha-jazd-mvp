"""Informational fuel estimate for manual trips: the pure function app/fuel.py. Synthetic data only."""
from datetime import date
from types import SimpleNamespace

import pytest

from app.fuel import PRICE_PER_LITRE_MAX, PRICE_PER_LITRE_MIN, estimate_trip_fuel


def refuel(day, liters=40.0, total=60.0, foreign=False, rid=1):
    return SimpleNamespace(id=rid, refuel_date=day, liters=liters, total_price_eur=total, is_foreign=foreign)


TRIP_DAY = date(2026, 3, 10)


def est(km=100.0, consumption=6.0, refuels=(), day=TRIP_DAY):
    return estimate_trip_fuel(km, consumption, list(refuels), day)


# ---- the pure function ----

def test_cost_is_litres_times_the_price_of_the_last_refuel_on_or_before_the_trip():
    r = est(refuels=[refuel(date(2026, 3, 1), 40, 60, rid=1), refuel(date(2026, 3, 5), 40, 70, rid=2), refuel(date(2026, 3, 20), 40, 99, rid=3)])
    assert r == {"litres": 6.0, "price_per_litre": 1.75, "price_date": "2026-03-05", "cost_eur": 10.5}


def test_a_same_day_refuel_counts_as_earlier():
    r = est(refuels=[refuel(date(2026, 3, 1), 40, 60, rid=1), refuel(TRIP_DAY, 40, 80, rid=2)])
    assert r["price_date"] == "2026-03-10" and r["price_per_litre"] == 2.0 and r["cost_eur"] == 12.0


def test_two_refuels_on_the_same_day_use_the_one_with_the_higher_id():
    r = est(refuels=[refuel(TRIP_DAY, 40, 60, rid=1), refuel(TRIP_DAY, 40, 80, rid=2)])
    assert r["price_per_litre"] == 2.0


@pytest.mark.parametrize("bad", [
    refuel(date(2026, 3, 8), liters=0, total=60), refuel(date(2026, 3, 8), liters=-5, total=60),
    refuel(date(2026, 3, 8), liters=40, total=0), refuel(date(2026, 3, 8), liters=40, total=None),
    refuel(date(2026, 3, 8), liters=40, total=-3), refuel(date(2026, 3, 8), liters=40, total=60, foreign=True),
])
def test_unusable_refuels_are_skipped_and_the_previous_usable_one_is_used(bad):
    r = est(refuels=[refuel(date(2026, 3, 2), 40, 60, rid=1), bad])
    assert r["price_date"] == "2026-03-02" and r["price_per_litre"] == 1.5 and r["cost_eur"] == 9.0


def test_no_priced_refuel_gives_null_cost_but_litres_are_still_returned():
    for refuels in ([], [refuel(date(2026, 3, 20), 40, 60)], [refuel(date(2026, 3, 2), 0, 60)], [refuel(date(2026, 3, 2), 40, 60, foreign=True)]):
        assert est(refuels=refuels) == {"litres": 6.0, "price_per_litre": None, "price_date": None, "cost_eur": None}


def test_vehicle_without_declared_consumption_gives_nothing():
    for consumption in (None, 0, -1):
        assert est(consumption=consumption, refuels=[refuel(date(2026, 3, 2))]) == {
            "litres": None, "price_per_litre": None, "price_date": None, "cost_eur": None}


def test_price_outside_the_sane_band_is_unknown_and_does_not_fall_back_to_an_older_refuel():
    older = refuel(date(2026, 3, 1), 40, 60, rid=1)
    for total in (10.0, 400.0):   # 0.25 and 10 EUR per litre
        r = est(refuels=[older, refuel(date(2026, 3, 5), 40, total, rid=2)])
        assert r == {"litres": 6.0, "price_per_litre": None, "price_date": None, "cost_eur": None}
    # the band limits themselves are accepted
    assert est(refuels=[refuel(date(2026, 3, 5), 10, 10 * PRICE_PER_LITRE_MIN)])["cost_eur"] is not None
    assert est(refuels=[refuel(date(2026, 3, 5), 10, 10 * PRICE_PER_LITRE_MAX)])["cost_eur"] is not None


def test_zero_or_missing_km_and_rounding():
    assert est(km=0, refuels=[refuel(date(2026, 3, 5))])["cost_eur"] == 0.0
    assert est(km=None, refuels=[refuel(date(2026, 3, 5))])["litres"] is None
    r = est(km=33.3, consumption=5.7, refuels=[refuel(date(2026, 3, 5), 41.3, 62.17)])
    assert r["litres"] == 1.9 and r["price_per_litre"] == 1.505 and r["cost_eur"] == 2.86


def test_the_function_does_not_change_its_input():
    refuels = [refuel(date(2026, 3, 5)), refuel(date(2026, 3, 1), rid=2)]
    snapshot = [(r.id, r.refuel_date, r.liters, r.total_price_eur) for r in refuels]
    estimate_trip_fuel(10, 6, refuels, TRIP_DAY)
    assert [(r.id, r.refuel_date, r.liters, r.total_price_eur) for r in refuels] == snapshot
