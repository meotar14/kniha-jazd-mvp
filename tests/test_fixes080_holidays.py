"""0.8.0 X5: the year of GET /holidays is validated (422 in Slovak, never a 500) and a GET can never write silly years."""
import pytest

from app import main, models


@pytest.mark.parametrize("year", ["99999", "0", "-5", "1", "1969", "2101"])
def test_get_holidays_with_a_silly_year_is_422_and_writes_nothing(client, db, year):
    before = db.query(models.Holiday).count()
    r = client.get(f"/holidays?year={year}")
    assert r.status_code == 422, (year, r.status_code, r.text)
    detail = r.json()["detail"]
    assert detail[0]["loc"][-1] == "year" and detail[0]["msg"].startswith("Hodnota"), detail
    db.expire_all()
    assert db.query(models.Holiday).count() == before


def test_get_holidays_text_year_is_422(client):
    assert client.get("/holidays?year=abc").status_code == 422


@pytest.mark.parametrize("year", [1970, 2026, 2100])
def test_get_holidays_with_the_range_edges_works(client, year):
    r = client.get(f"/holidays?year={year}")
    assert r.status_code == 200, r.text
    assert len(r.json()) == 15 and all(h["holiday_date"].startswith(str(year)) for h in r.json())


def test_get_holidays_without_year_still_lists_the_current_year(client):
    assert client.get("/holidays").status_code == 200


@pytest.mark.parametrize("year", [0, 1, -5, 99999, 1969, 2101])
def test_ensure_holidays_for_year_refuses_silly_years_without_writing_or_raising(db, year):
    main.ensure_holidays_for_year(db, year)
    db.expire_all()
    assert db.query(models.Holiday).count() == 0


@pytest.mark.parametrize("path", ["/month-plans", "/trips", "/trips.csv", "/trips.xlsx"])
def test_year_filters_beyond_the_integer_range_are_422_not_500(client, path):
    r = client.get(f"{path}?year=99999999999999999999")
    assert r.status_code == 422, (path, r.status_code)
    assert client.get(f"{path}?year=2026").status_code == 200
