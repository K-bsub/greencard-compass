"""The simple forecasts, and the test bench that scores them."""

import numpy as np
import pandas as pd
import pytest

from src.models.bench import compare, errors, histories, month_starts, periods, replay, report, score
from src.models.simple import METHODS, average, seasonal
from src.pipeline.load_bulletins import OUTPUT, month_number, read
from tests.conftest import ROOT

OURS = {name: method for name, method in METHODS.items() if "old" not in name}
START = 2010 * 12


@pytest.fixture(scope="module")
def data():
    return read(ROOT / OUTPUT)


def frame(days, category="EB2", country="IND", start=START, table="FAD"):
    """A series in the shape of our data. None: Current."""
    months = start + np.arange(len(days))
    dates = pd.to_datetime([None if d is None else pd.Timestamp("2000-01-01") + pd.Timedelta(days=d) for d in days])
    return pd.DataFrame({
        "bulletin_year": months // 12, "bulletin_month": months % 12 + 1, "table_type": table, "category": category,
        "chargeability": country, "priority_date": dates, "is_current": dates.isna(), "is_unavailable": False})


# --- The methods ---

@pytest.mark.parametrize("name", OURS)
def test_a_cutoff_that_never_moves_stays(name):
    assert OURS[name](np.full(200, 5000.0), START, 24) == pytest.approx(np.full(24, 5000.0))


@pytest.mark.parametrize("name", [name for name in OURS if name != "No change"])
def test_a_steady_speed_continues_from_the_latest_cutoff(name):
    past = 20.0 * np.arange(200)
    past[[150, 170, 171]] = np.nan  # months without a date don't change the speed
    assert OURS[name](past, START, 24) == pytest.approx(past[-1] + 20 * np.arange(1, 25))


@pytest.mark.parametrize("name", OURS)
def test_one_date_after_a_long_time_without_is_enough(name):
    past = np.full(100, np.nan)
    past[-1] = 5000
    assert OURS[name](past, START, 3) == pytest.approx([5000] * 3)


def test_forecasts_start_near_the_latest_cutoff(data):
    """Problem 3 of the plan: the first version started from its trend line instead."""
    latest = month_number(data).max()
    for key, (first, days) in histories(data).items():
        if first + len(days) - 1 == latest and not np.isnan(days[-1]):
            for name in ("No change", "Average speed, 10 years"):
                step = OURS[name](days, first + len(days) - 1, 1)[0] - days[-1]
                assert abs(step) <= 100, (key, name, step)


def test_only_the_last_years_count():
    past = np.concatenate([np.zeros(100), 30.0 * np.arange(1, 37)])
    assert average(past, START, 1, years=3)[0] - past[-1] == pytest.approx(30)
    assert average(past, START, 1, years=10)[0] - past[-1] == pytest.approx(30 * 36 / 120)


def test_seasonal_moves_in_the_right_month():
    months = START + np.arange(121)
    past = np.cumsum(np.where(months % 12 == 9, 120.0, 0.0))  # only in October
    ahead = seasonal(past, months[-1], 12)
    moves = np.diff(np.concatenate([[past[-1]], ahead]))
    assert [(months[-1] + 1 + i) % 12 for i in np.flatnonzero(moves)] == [9]
    assert moves.max() == pytest.approx(120)


# --- The bench ---

def test_nothing_later_can_change_a_forecast(data):
    """Forecasts made up to 2018 are the same whether or not the later bulletins exist."""
    some = data[data["category"].isin(["EB2", "F2A"]) & data["chargeability"].isin(["IND", "MEX"])]
    end = 2018 * 12
    keys = ["table_type", "category", "chargeability", "month", "ahead"]
    early = replay(some[month_number(some) <= end]).set_index(keys)
    late = replay(some).set_index(keys).loc[early.index]
    assert len(early) > 1000
    pd.testing.assert_frame_equal(early, late)


def test_a_method_is_never_given_the_future():
    seen = []

    def spy(past, month, ahead):
        seen.append((month, len(past), past[-1]))
        return np.full(ahead, past[-1])
    replay(frame([10 * i for i in range(60)]), {"spy": spy})
    epoch = (pd.Timestamp("2000-01-01") - pd.Timestamp("1970-01-01")).days
    assert seen and all(length == month - START + 1 and last == epoch + 10 * (length - 1) for month, length, last in seen)


def test_errors_are_the_days_off():
    off = errors(replay(frame([10 * i for i in range(80)]), OURS), OURS)
    scores = score(off, OURS)
    assert list(scores.loc["No change"][[1, 3, 6, 12, 24, 36]]) == [10, 30, 60, 120, 240, 360]
    assert scores.loc["Average speed, 3 years"].max() == pytest.approx(0)
    assert compare(off, "Average speed, 3 years", 12)[0] == pytest.approx(0)


def test_months_without_a_date_are_neither_made_nor_scored():
    days = [10 * i for i in range(60)]
    days[40] = days[50] = None
    forecasts = replay(frame(days), {"No change": METHODS["No change"]}, [1])
    assert START + 40 not in set(forecasts["month"])
    assert list(forecasts.loc[forecasts["actual"].isna(), "month"]) == [START + 39, START + 49]
    assert not {START + 39, START + 49} & set(errors(forecasts, ["No change"])["month"])


def test_countries_that_share_a_date_count_once():
    days = [10 * i for i in range(60)]
    one = errors(replay(frame(days), OURS), OURS)
    three = errors(replay(pd.concat([frame(days, country=c) for c in ("IND", "ROW", "CHN")]), OURS), OURS)
    pd.testing.assert_frame_equal(one, three)


def test_no_forecast_is_later_than_its_bulletin():
    # A cutoff that catches up fast, close to the bulletin's own month
    days = [(pd.Timestamp("2010-01-01") - pd.Timestamp("2000-01-01")).days - 1500 + 70 * i for i in range(37)] + [None] * 20
    forecasts = replay(frame(days), OURS)
    limit = month_starts(forecasts["month"] + forecasts["ahead"])
    assert (forecasts[list(OURS)].max(axis=1) <= limit).all()
    assert (forecasts["Average speed, 3 years"] == limit).any()


def test_the_two_periods_do_not_overlap():
    off = pd.DataFrame({"month": [24180, 24188, 24189, 24200], "ahead": [3, 3, 3, 3]})
    early, late = periods(off).values()
    assert list(early["month"]) == [24180] and list(late["month"]) == [24189, 24200]


def test_the_report_has_every_method(data):
    text = report(data[(data["category"] == "F4") & (data["chargeability"] == "MEX")], horizons=[1, 12])
    assert all(text.count(f"| {name} |") >= 4 for name in METHODS)
    assert "nan" not in text
