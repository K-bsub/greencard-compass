"""The variables for the forecasts, above all that none of them uses later information."""

import numpy as np
import pandas as pd
import pytest

from src.models import variables as v
from src.pipeline.load_bulletins import SERIES

MONTHS = [2016 * 12 + 8, 2017 * 12 + 9, 2020 * 12 + 5, 2020 * 12 + 9, 2022 * 12 + 11, 2024 * 12 + 9,
          2025 * 12 + 10, 2026 * 12 + 2, 2026 * 12 + 9, 2027 * 12]


@pytest.fixture(scope="module")
def sources():
    return v.load()


@pytest.fixture(scope="module")
def table(sources):
    return v.variables(sources)


def as_known(sources: dict, month: int) -> dict:
    """The same sources, with everything removed that came out later. Of the bulletins, the last year is enough."""
    day = v.known_on(month)
    bulletins, events, limits = sources["bulletins"], sources["events"], sources["limits"]
    months = bulletins["bulletin_year"] * 12 + bulletins["bulletin_month"] - 1
    reports = sources["reports"][sources["reports"]["published"] <= day]
    events = events[events["start"] <= day].copy()
    events.loc[events["end"] > day, "end"] = pd.NaT
    return {
        "bulletins": bulletins[months.between(month - 12, month)],
        "inventory": sources["inventory"][sources["inventory"]["as_of"].isin(reports["as_of"])],
        "reports": reports,
        "economy": sources["economy"][sources["economy"]["day"] <= day],
        "limits": limits[limits["bulletin"] <= f"{month // 12}-{month % 12 + 1:02}"],
        "events": events,
    }


@pytest.mark.parametrize("month", MONTHS)
def test_no_variable_uses_later_information(sources, table, month):
    then = v.variables(as_known(sources, month))
    then, now = (t[t["month"] == month].set_index(SERIES).sort_index() for t in (then, table))
    assert len(now) > 20
    pd.testing.assert_frame_equal(then, now)


def test_a_bulletin_is_written_during_the_month_before():
    assert v.known_on(2027 * 12) == pd.Timestamp("2026-12-01")
    assert v.known_on(2026 * 12 + 11) == pd.Timestamp("2026-11-01")


def test_reports_are_used_only_after_they_came_out(sources):
    reports = sources["reports"]
    assert (reports["published"] > reports["as_of"]).all()
    assert set(reports["as_of"]) == set(sources["inventory"]["as_of"])


def value(table, month, name, *series):
    rows = table[table["month"] == month]
    if series:
        rows = rows[(rows[SERIES] == pd.Series(series, index=SERIES)).all(axis=1)]
        assert len(rows) == 1
    return rows[name].iloc[0]


def test_limits_change_when_a_bulletin_states_them(table):
    india = "FAD", "EB2", "IND"
    assert value(table, 2020 * 12 + 7, "limit", *india) == 140_000  # August 2020
    assert value(table, 2020 * 12 + 8, "limit", *india) == 156_253  # September 2020
    assert value(table, 2020 * 12 + 9, "limit", *india) == 261_500  # October 2020, the next fiscal year
    assert value(table, 2021 * 12 + 8, "limit", *india) == 262_288
    assert value(table, 2026 * 12 + 9, "limit", *india) == 140_000
    assert np.isnan(value(table, 2026 * 12 + 9, "limit", "FAD", "F4", "IND"))


def test_economy_uses_the_first_numbers(table):
    assert value(table, 2020 * 12 + 4, "unemployment") == 3.5  # May 2020, written in April: before the pandemic numbers
    assert value(table, 2020 * 12 + 6, "unemployment") == 14.7  # later revised to 14.8


def test_politics(table):
    before, after = 2017 * 12 + 1, 2017 * 12 + 2  # known on January 1 and on February 1, 2017
    assert value(table, before, "republican_president") == 0
    assert value(table, after, "republican_president") == 1
    assert value(table, 2026 * 12, "shutdown_days") == 42  # the shutdown that the first version missed
    assert value(table, 2026 * 12 + 11, "shutdown_days") == 42 - 31 + 3 + 75
    assert value(table, 2020 * 12 + 6, "pause_worldwide") == 1
    assert value(table, 2021 * 12 + 4, "pause_worldwide") == 0


def test_events_follow_each_other(sources):
    events = sources["events"]
    for kind in ("president", "senate", "house"):
        rows = events[events["kind"] == kind]
        assert (rows["start"].iloc[1:].to_numpy() == rows["end"].iloc[:-1].to_numpy()).all()
        assert rows["end"].isna().tolist() == [False] * (len(rows) - 1) + [True]
        assert set(rows["value"]) == {"R", "D"}
    assert (events["end"].isna() | (events["end"] > events["start"])).all()


def line(*rows):
    return v.Line(pd.DataFrame(rows, columns=["priority", "pending", "hidden"]))


def test_people_ahead_of_a_date():
    people = line(("2014-01", 10, 0), ("2014-02", 28, 0), ("2014-04", 0, 1))
    assert people.before(pd.Timestamp("2014-01-01")) == 0
    assert people.before(pd.Timestamp("2014-02-01")) == 10
    assert people.before(pd.Timestamp("2014-02-15")) == 24  # half of February
    assert people.before(pd.Timestamp("2020-01-01")) == 38 + v.HIDDEN


def test_nothing_is_known_inside_the_earliest_years():
    people = line(("<2017-01", 5, 0), ("<2017-12", 6, 0), ("2017-01", 7, 0))
    assert np.isnan(people.before(pd.Timestamp("2016-12-31")))
    assert people.before(pd.Timestamp("2017-01-01")) == 11
    assert people.before(pd.Timestamp("2017-02-01")) == 18


def test_every_variable_has_values(table):
    recent = table[table["month"] >= 2015 * 12 + 9]
    assert recent[v.VARIABLES].notna().any().all()
    assert recent[v.ECONOMY + v.POLITICS].notna().all().all()
    assert not table.duplicated(SERIES + ["month"]).any()
