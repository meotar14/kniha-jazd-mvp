"""Informational fuel estimate for a manual trip. ONE pure function: no database, no I/O, nothing is stored.

The figure is an ESTIMATE (declared consumption x the price of the last refuel), not an invoice, a reimbursement
or tax evidence. Callers must label it as an estimate.
"""
from datetime import date

PRICE_PER_LITRE_MIN = 0.5   # EUR per litre; below this (or above the maximum) the price counts as unknown
PRICE_PER_LITRE_MAX = 5.0

_UNKNOWN = {"litres": None, "price_per_litre": None, "price_date": None, "cost_eur": None}


def estimate_trip_fuel(km, consumption_l_per_100km, refuels, trip_date: date) -> dict:
    """Return {litres, price_per_litre, price_date, cost_eur}; values are None where they cannot be computed.

    refuels: the refuels of the SAME vehicle (objects with id, refuel_date, liters, total_price_eur, is_foreign).
    Price per litre = total / litres of the LAST usable refuel on or before trip_date (a same-day refuel counts as
    earlier; several on one day: the highest id). Usable: not foreign, litres > 0, total price > 0. If that refuel's
    price per litre is outside the sane band the price is unknown (no fall back to an older refuel).
    No declared consumption: nothing is returned. No usable price: litres only, cost None.
    """
    if km is None or consumption_l_per_100km is None or consumption_l_per_100km <= 0 or km < 0:
        return dict(_UNKNOWN)
    litres = km * consumption_l_per_100km / 100.0
    result = {"litres": round(litres, 2), "price_per_litre": None, "price_date": None, "cost_eur": None}

    usable = [
        r for r in refuels
        if not r.is_foreign and r.refuel_date <= trip_date
        and r.liters is not None and r.liters > 0 and r.total_price_eur is not None and r.total_price_eur > 0
    ]
    if not usable:
        return result
    last = max(usable, key=lambda r: (r.refuel_date, r.id))
    price = last.total_price_eur / last.liters
    if not PRICE_PER_LITRE_MIN <= price <= PRICE_PER_LITRE_MAX:
        return result
    result["price_per_litre"] = round(price, 3)
    result["price_date"] = last.refuel_date.isoformat()
    result["cost_eur"] = round(litres * price, 2)
    return result
