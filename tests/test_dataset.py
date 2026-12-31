"""The committed data is complete, and holds dates known from the bulletins."""

import json

import pandas as pd
import pytest

from src.pipeline.load_bulletins import (
    COLUMNS, EARLY, MONTH, OUTPUT, SERIES, SOURCE_NOTE, check, month_name, month_number, read, with_movement,
)


@pytest.fixture(scope="module")
def data():
    from tests.conftest import ROOT
    return read(ROOT / OUTPUT)


def test_it_passes_the_checks(data):
    check(data)


def test_each_table_starts_when_we_say(data):
    first = month_number(data).groupby(data["table_type"]).min().map(month_name)
    assert first.to_dict() == {"FAD": "1991-10", "DFF": "2015-10"}


def test_movement_matches_the_dates(data):
    again = with_movement(data.drop(columns="delta_days"))[COLUMNS]
    pd.testing.assert_series_equal(again["delta_days"], data["delta_days"].astype("Int64"))


def test_the_source_note_matches_the_data(data):
    assert json.loads(SOURCE_NOTE.read_text())["latest_bulletin"] == month_name(month_number(data).max())


def test_the_early_bulletins_are_kept(data):
    for path, count in zip(EARLY, (17_994, 660), strict=True):
        early = read(path)
        assert len(early.merge(data, on=[*SERIES, *MONTH, "priority_date", "is_current"])) == len(early) == count


def test_the_impossible_value_is_left_out(data):
    philippines = data[(data["category"] == "EB2") & (data["chargeability"] == "PHL")]
    assert not ((philippines["bulletin_year"] == 1992) & (philippines["bulletin_month"] == 4)).any()


@pytest.mark.parametrize("year, month, table, category, country, cutoff", [
    # From original bulletins. The history table has another value for the ones marked *.
    (2002, 1, "FAD", "F4", "PHL", "1979-11-15"),
    (2006, 8, "FAD", "F2A", "ROW", "1999-09-08"),  # *
    (2009, 2, "FAD", "F4", "ROW", "1998-02-15"),  # *
    (2009, 2, "FAD", "EB3O", "MEX", "2001-10-15"),  # *
    (2011, 1, "FAD", "F2B", "MEX", "1992-06-22"),
    (2013, 3, "FAD", "EB3O", "MEX", "2007-03-01"),  # *
    (2014, 10, "FAD", "EB2", "IND", "2009-05-01"),
    (2020, 10, "DFF", "EB3S", "IND", "2015-01-01"),
    (2026, 4, "FAD", "EB2", "IND", "2014-07-15"),
    (2027, 1, "FAD", "EB2", "IND", "2014-03-01"),
    (2027, 1, "DFF", "EB2", "IND", "2015-01-15"),
    (2027, 1, "FAD", "EB2", "ROW", "2026-01-01"),
])
def test_known_cutoffs(data, year, month, table, category, country, cutoff):
    cell = data[(data["bulletin_year"] == year) & (data["bulletin_month"] == month)
                & (data["table_type"] == table) & (data["category"] == category)
                & (data["chargeability"] == country)]
    assert cell["priority_date"].dt.strftime("%Y-%m-%d").tolist() == [cutoff]
