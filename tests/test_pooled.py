"""The pooled model and the risk of moving backward: what they know, and when they knew it."""

import numpy as np
import pandas as pd
import pytest

from src.models import pooled, risk
from src.models.bench import HISTORY, histories
from src.models.pooled import PAST, examples, fit, predict, walk
from src.models.simple import average
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_number, read
from tests.conftest import ROOT

CUT = 2018 * 12  # January 2018


@pytest.fixture(scope="module")
def data():
    return read(ROOT / OUTPUT)


@pytest.fixture(scope="module")
def rows(data):
    return examples(data)


@pytest.fixture(scope="module")
def known(data):
    """What could be known in January 2018"""
    return data[month_number(data) <= CUT]


@pytest.fixture
def few_trees(monkeypatch):
    monkeypatch.setitem(pooled.TREES, "max_iter", 10)


def test_every_input_matches_a_plain_count(data, rows):
    past = histories(data)
    for row in rows.sample(300, random_state=1).to_dict("records"):
        first, days = past[row["table_type"], row["category"], row["chargeability"]]
        i = row["month"] - first
        days = days[:i + 1]
        now, moves = days[-1], np.diff(days[-37:])
        moves = moves[~np.isnan(moves)]
        assert i >= HISTORY and row["now"] == now
        for years in (1, 3, 10):
            assert row[f"speed_{years}"] == pytest.approx(average(days, row["month"], 1, years)[0] - now)
        for months in (1, 6):
            assert row[f"move_{months}"] == pytest.approx((now - days[-1 - months]) / months, nan_ok=True)
        assert row["below"] == np.nanmax(days[-61:]) - now
        other = np.flatnonzero(~np.isnan(days) & (days != now))
        since = days[other[-1] + 1:] if len(other) else days
        assert row["still"] == len(since) - 1 - np.flatnonzero(~np.isnan(since))[0] or np.isnan(since[0])
        assert row["back"] == pytest.approx((moves < 0).mean() if len(moves) else np.nan, nan_ok=True)
        assert row["fiscal_month"] == (row["month"] % 12 - 9) % 12


def test_the_inputs_use_nothing_from_later(rows, known):
    before = rows[rows["month"] <= CUT].reset_index(drop=True)
    pd.testing.assert_frame_equal(examples(known)[[*SERIES, "month", "now", "weight", *PAST]],
                                  before[[*SERIES, "month", "now", "weight", *PAST]])


def test_the_later_cutoffs_are_the_right_ones(rows):
    later = rows.set_index([*SERIES, "month"])["now"]
    for ahead in (1, 12, 60):
        some = rows.dropna(subset=f"after_{ahead}").sample(100, random_state=ahead)
        index = pd.MultiIndex.from_frame(some[SERIES].assign(month=some["month"] + ahead))
        found = later.reindex(index)
        assert (found.to_numpy() == some[f"after_{ahead}"].to_numpy()).all()


def test_a_model_learns_only_from_what_had_happened(rows, known, few_trees):
    for ahead in (1, 12):
        now = rows[rows["month"] == CUT]
        np.testing.assert_array_equal(predict(fit(rows, ahead, CUT), now, ahead), predict(fit(examples(known), ahead, CUT), now, ahead))


def test_each_year_gets_the_model_of_its_first_month(rows, few_trees):
    start = 2017 * 12 + 9
    found = walk(rows, 6, since=start)
    year = rows["month"].between(start, start + 11)
    np.testing.assert_array_equal(found[year], predict(fit(rows, 6, start), rows[year], 6))
    assert found[rows["month"] < start].isna().all() and found[rows["month"] >= start].notna().all()


def test_no_forecast_is_later_than_its_bulletin(rows, few_trees):
    for ahead in (1, 60):
        latest = rows[rows["month"] == rows["month"].max()]
        cutoff = pd.to_datetime(predict(fit(rows, ahead, rows["month"].max()), latest, ahead), unit="D")
        month = int(latest["month"].iloc[0]) + ahead
        assert (cutoff <= pd.Timestamp(month // 12, month % 12 + 1, 1)).all()


def test_too_few_examples_give_no_model(rows):
    assert fit(rows, 12, int(rows["month"].min()) + 13) is None


# --- The risk of moving backward ---

def test_moving_back_matches_a_plain_count(data):
    found = risk.moved_back(data).set_index([*SERIES, "month"])["back_soon"]
    values = {key: dict(zip(month_number(part), zip(part["priority_date"], part["is_unavailable"])))
              for key, part in data.groupby(SERIES)}
    checked = {0: 0, 1: 0}
    for (table, category, country, month), back in found.items():
        months = values[table, category, country]
        date = months.get(month, (pd.NaT, False))[0]
        if pd.isna(date):
            continue
        assert np.isnan(back) == (month + risk.AHEAD > max(months))
        if not np.isnan(back):
            later = [months[m] for m in range(month + 1, month + 13) if m in months]
            assert back == any(closed or (pd.notna(day) and day < date) for day, closed in later)
            checked[int(back)] += 1
    assert min(checked.values()) > 1000


def test_the_chances_use_nothing_from_later(data, rows, known):
    def chances(df):
        table = examples(df).merge(risk.moved_back(df), on=[*SERIES, "month"], how="left")
        return risk.chances(table, CUT, table[table["month"] == CUT].reset_index(drop=True), PAST)
    found = chances(data)
    pd.testing.assert_frame_equal(found, chances(known))
    assert ((found > 0) & (found < 1)).all(axis=None)
