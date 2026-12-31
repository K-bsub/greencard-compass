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
    assert first.to_dict() == {"FAD": "2014-10", "DFF": "2015-10"}


def test_movement_matches_the_dates(data):
    again = with_movement(data.drop(columns="delta_days"))[COLUMNS]
    pd.testing.assert_series_equal(again["delta_days"], data["delta_days"].astype("Int64"))


def test_the_source_note_matches_the_data(data):
    assert json.loads(SOURCE_NOTE.read_text())["latest_bulletin"] == month_name(month_number(data).max())


def test_the_early_bulletins_are_kept(data):
    early = read(EARLY)
    assert len(early.merge(data, on=[*SERIES, *MONTH, "priority_date", "is_current"])) == len(early) == 660


@pytest.mark.parametrize("year, month, table, category, country, cutoff", [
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
