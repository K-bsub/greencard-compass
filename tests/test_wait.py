"""The Predictor's ranges: when the cutoff passes a priority date."""

import numpy as np
import pandas as pd
import pytest

from src.models.wait import GAPS, HORIZON, check, forecast, guess, ranges, replay, shares, speed
from src.pipeline.load_bulletins import OUTPUT, month_number, read
from tests.conftest import ROOT


@pytest.fixture(scope="module")
def data():
    return read(ROOT / OUTPUT)


@pytest.fixture(scope="module")
def past(data):
    return replay(data)


def series(values, first="2000-01"):
    """Bulletins with one series: dates, "C" or "U"."""
    months = pd.period_range(first, periods=len(values), freq="M")
    return pd.DataFrame({
        "bulletin_year": months.year, "bulletin_month": months.month,
        "table_type": "FAD", "category": "EB2", "chargeability": "IND",
        "priority_date": pd.to_datetime([None if v in ("C", "U") else v for v in values]),
        "is_current": [v == "C" for v in values], "is_unavailable": [v == "U" for v in values],
    })


def steady(months, days=30):
    return [f"{day:%Y-%m-%d}" for day in pd.date_range("1995-01-01", periods=months, freq=f"{days}D")]


def test_the_same_day_as_the_cutoff_is_not_reached():
    assert list(guess([0, 29, 30, 31], 30)) == [1, 1, 2, 2]


def test_a_steady_cutoff_is_guessed_exactly():
    rows = replay(series(steady(200)))
    ended = rows.dropna(subset=["actual"])
    assert len(ended) > 1000 and (ended["actual"] == ended["guess"]).all()
    waiting = rows[rows["actual"].isna()]
    assert (waiting["guess"] > waiting["seen"]).all()


def test_current_reaches_every_date_and_unavailable_none():
    rows = replay(series(steady(60) + ["U", "U", "C"]))
    last = rows[rows["month"] == rows["month"].max()]  # the last month with a date
    assert list(last["gap"]) == list(GAPS) and (last["actual"] == 3).all()


def test_waits_that_have_not_ended_count_as_longer():
    length, ended = np.array([1., 2, 3, 4]), np.array([True, True, False, False])
    assert list(shares(length, ended)) == [1, 2, np.inf]
    assert list(shares(length, np.ones(4, bool))) == [1, 2, 4]


def test_ranges_use_only_what_was_known(data, past):
    now = 2015 * 12
    known = replay(data[month_number(data) <= now])
    np.testing.assert_array_equal(ranges(past, now), ranges(known, now))


def test_a_longer_guess_never_gets_an_earlier_range(past):
    found = ranges(past, int(past["month"].max()) + 1)
    assert not np.isnan(found).any() and (found >= 1).all()
    assert (found[:, 0] <= found[:, 1]).all() and (found[:, 1] <= found[:, 2]).all()
    assert all((a <= b).all() for a, b in zip(found, found[1:]))


def test_the_ranges_held_the_real_month_most_of_the_time(past):
    rows = check(past)
    assert len(rows) > 40_000
    assert (rows["inside"] + rows["sooner"] + rows["later"] == 1).all()
    assert rows.groupby("table_type")["inside"].mean().between(0.7, 0.9).all()


def test_the_forecast_starts_from_the_latest_month(data, past):
    found = forecast(data, past)
    latest = data[month_number(data) == month_number(data).max()].dropna(subset=["priority_date"])
    names = {"-".join(key) for key in zip(latest["table_type"], latest["category"], latest["chargeability"])}
    assert found["speeds"] and set(found["speeds"]) <= names
    assert all(wait is None or 1 <= wait <= HORIZON for row in found["ranges"] for wait in row)


def test_the_speed_of_a_known_series(data, past):
    """EB-2 India in Final Action Dates: April 15, 2008 in January 2017, March 1, 2014 in January 2027."""
    until = data[month_number(data) <= 2027 * 12]
    days = (pd.Timestamp("2014-03-01") - pd.Timestamp("2008-04-15")).days
    assert forecast(until, past)["speeds"]["FAD-EB2-IND"] == [round(days / 120, 4), "2017-01"]


def test_speed_counts_all_months_of_ten_years():
    assert speed(np.arange(0, 3000, 10.0)) == 10
