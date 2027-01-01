"""The Predictor's ranges: when the cutoff passes a priority date."""

import numpy as np
import pandas as pd
import pytest

from src.models import pooled
from src.models.bench import HORIZONS, RECENT, month_starts
from src.models.wait import (GAPS, HORIZON, LONGEST_GUESS, check, days_off, far_reached, forecast, guess, hopeful, judge,
                             learn, paths, ranges, replay, shares, simple_moves)
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_number, read
from tests.conftest import ROOT


@pytest.fixture(scope="module")
def data():
    return read(ROOT / OUTPUT)


@pytest.fixture(scope="module")
def rows(data):
    return pooled.examples(data)


@pytest.fixture(scope="module")
def moves(rows):
    return pooled.moves(rows)


@pytest.fixture(scope="module")
def past(data, moves):
    return replay(data, moves)


@pytest.fixture(scope="module")
def checked(past):
    return check(past)


@pytest.fixture(scope="module")
def page(data):
    return forecast(data)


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


def simple_replay(df):
    return replay(df, simple_moves(pooled.examples(df)))


def moved(*days):
    """A forecast for the 7 numbers of months in HORIZONS"""
    return pd.DataFrame([days], columns=HORIZONS)


def test_the_path_is_a_straight_line_between_the_forecasts():
    path = paths(moved(10, 30, 60, 120, 360, 480, 600))[0]
    assert list(path[:12]) == list(range(10, 130, 10))
    assert (path[17], path[23], path[59], path[119]) == (240, 360, 600, 1200)


def test_a_fall_does_not_take_back_what_was_reached():
    path = paths(moved(10, 30, -60, -60, -60, 0, 60))[0]
    assert list(path[:3]) == [10, 20, 30] and (np.diff(path) >= 0).all() and path[35] == 30


def test_the_same_day_as_the_cutoff_is_not_reached():
    path = paths(moved(*(30 * ahead for ahead in HORIZONS)))[0]
    assert list(guess([0, 29, 30, 31], path)) == [1, 1, 2, 2]
    assert list(guess([3599, 3600], path)) == [LONGEST_GUESS, LONGEST_GUESS + 1]


def test_only_priority_dates_that_somebody_could_have(past):
    assert (past["now"] + past["gap"] < month_starts(past["month"])).all()
    assert set(past["gap"]) == set(GAPS)


def test_a_steady_cutoff_is_guessed_exactly():
    rows = simple_replay(series(steady(200)))
    rows = rows[rows["guess"] <= LONGEST_GUESS]
    ended = rows.dropna(subset=["actual"])
    assert len(ended) > 1000 and (ended["actual"] == ended["guess"]).all()
    waiting = rows[rows["actual"].isna()]
    assert (waiting["guess"] > waiting["seen"]).all()


def test_current_reaches_every_date_and_unavailable_none():
    rows = simple_replay(series(steady(60) + ["U", "U", "C"], "2010-01"))
    last = rows[rows["month"] == rows["month"].max()]  # the last month with a date
    assert list(last["gap"]) == list(GAPS) and (last["actual"] == 3).all()


def test_waits_that_have_not_ended_count_as_longer():
    length, ended = np.array([1., 2, 3, 4]), np.array([True, True, False, False])
    assert list(shares(length, ended)) == [1, 2, np.inf]
    assert list(shares(length, np.ones(4, bool))) == [1, 2, 4]


def test_ranges_use_only_what_was_known(data, moves, past):
    """test_pooled.py checks the same for the forecasts that they start from"""
    now = 2015 * 12
    known = replay(data[month_number(data) <= now], moves[moves["month"] <= now])
    for late, early in zip(learn(past, now), learn(known, now)):
        np.testing.assert_array_equal(late, early)


def test_a_longer_guess_never_gets_an_earlier_range(past):
    found = ranges(past, int(past["month"].max()) + 1)
    assert not np.isnan(found).any() and (found >= 1).all()
    assert (found[:, 0] <= found[:, 1]).all() and (found[:, 1] <= found[:, 2]).all()
    assert all((a <= b).all() for a, b in zip(found, found[1:]))


def test_the_chances_match_a_plain_count():
    """100 guesses of 12 months that took 1, 2, ... 100 months. The longest 20 have not ended yet."""
    waits = np.arange(1.0, 101)
    past = pd.DataFrame({"table_type": "FAD", "category": "EB2", "month": 2000 * 12, "now": waits, "gap": 30, "guess": 12.0,
                         "actual": np.where(waits <= 80, waits, np.nan), "seen": np.where(waits <= 80, 200, 80)})
    found, chance = learn(past, 2010 * 12)
    assert list(chance[11]) == pytest.approx([0.12, 0.24, 0.60]) and list(found[11]) == [10, 50, np.inf]
    assert np.isnan(found[0]).all() and np.isnan(chance[0]).all()  # nothing to learn from


def test_a_longer_guess_never_gets_a_better_chance(past):
    low_to_high = learn(past, int(past["month"].max()) + 1)[1]
    assert ((low_to_high >= 0) & (low_to_high <= 1)).all()
    assert (np.diff(low_to_high, axis=0) <= 0).all() and (np.diff(low_to_high, axis=1) >= 0).all()


def test_the_chances_were_about_right(checked):
    """One year ahead. docs/wait-scores.md has all of them."""
    known = checked[checked["seen"] >= 12]
    for low in (0, 0.25, 0.5, 0.75):
        part = known[known["within_12"].between(low, low + 0.25)]
        assert abs(part["within_12"].mean() - (part["actual"] <= 12).mean()) < 0.1, low
    given, real = hopeful(checked)
    assert 0.25 < real <= 1 and 0.25 < given < 0.9


def test_the_ranges_held_the_real_month_most_of_the_time(checked):
    rows = judge(checked)
    assert len(rows) > 40_000
    assert (rows["inside"] + rows["sooner"] + rows["later"] == 1).all()
    assert rows.groupby("table_type")["inside"].mean().between(0.7, 0.9).all()


def test_dates_without_a_range_were_rarely_reached_soon(past):
    """The page says "Probably more than 5 years" for them"""
    assert far_reached(past) < 0.25


def test_the_forecast_starts_from_the_latest_month(data, page):
    found = page
    latest = data[month_number(data) == month_number(data).max()].dropna(subset=["priority_date"])
    names = {"-".join(key) for key in zip(latest["table_type"], latest["category"], latest["chargeability"])}
    assert found["cutoffs"] and set(found["cutoffs"]) <= names
    assert {name.rsplit("-", 1)[0] for name in found["cutoffs"]} <= set(found["back"])
    assert all(len(about["path"]) == LONGEST_GUESS == len(found["ranges"]) == len(found["chances"])
               for about in found["cutoffs"].values())
    assert all(wait is None or 1 <= wait <= HORIZON for row in found["ranges"] for wait in row)


def test_the_speed_of_a_known_series(rows):
    """EB-2 India in Final Action Dates: April 15, 2008 in January 2017, March 1, 2014 in January 2027."""
    row = rows[(rows[SERIES] == ["FAD", "EB2", "IND"]).all(axis=1) & (rows["month"] == 2027 * 12)]
    days = (pd.Timestamp("2014-03-01") - pd.Timestamp("2008-04-15")).days
    assert row["speed_10"].item() == pytest.approx(days / 120)


def test_how_far_off_we_were_matches_a_plain_count(data, rows, moves):
    cutoffs = {(*key, month): (day - pd.Timestamp("1970-01-01")).days for key, month, day in zip(
        data[SERIES].itertuples(index=False, name=None), month_number(data), data["priority_date"]) if pd.notna(day)}
    found = days_off(rows, moves)
    for key in (("FAD", "EB2", "IND"), ("DFF", "F4", "MEX")):
        mine = moves[(moves[SERIES] == list(key)).all(axis=1) & (moves["month"] >= RECENT)]
        off = [abs(now + move - cutoffs[*key, month + 12]) for month, now, move in zip(mine["month"], mine["now"], mine[12])
               if (*key, month + 12) in cutoffs]
        assert len(off) >= 24 and found[key] == pytest.approx(np.mean(off))
