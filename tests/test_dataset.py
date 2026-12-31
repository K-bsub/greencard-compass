"""The committed data is complete and agrees with itself."""

import pytest

from src.pipeline.build_dataset import compute_delta_days

SERIES = ["table_type", "category", "chargeability"]
MONTH = ["bulletin_year", "bulletin_month"]


def test_one_row_per_cell(bulletins):
    assert not bulletins.duplicated(SERIES + MONTH).any()


def test_each_cell_is_a_date_or_current_or_unavailable(bulletins):
    states = (bulletins["priority_date"].notna().astype(int)
              + bulletins["is_current"].astype(int) + bulletins["is_unavailable"].astype(int))
    assert (states == 1).all()


def test_no_month_is_missing(bulletins):
    months = bulletins.assign(n=bulletins["bulletin_year"] * 12 + bulletins["bulletin_month"])
    spans = months.groupby(SERIES)["n"].agg(["min", "max", "size"])
    assert (spans["max"] - spans["min"] + 1 == spans["size"]).all()


def test_cutoffs_are_earlier_than_their_bulletin(bulletins):
    dated = bulletins.dropna(subset=["priority_date"])
    bulletin = dated["bulletin_year"] * 12 + dated["bulletin_month"]
    cutoff = dated["priority_date"].map(lambda d: d.year * 12 + d.month)
    assert (cutoff <= bulletin).all()


def test_movement_matches_the_dates(bulletins):
    key = SERIES + MONTH
    saved = bulletins.set_index(key)["delta_days"].astype("Int64").sort_index()
    again = compute_delta_days(bulletins).set_index(key)["delta_days"].sort_index()
    assert saved.equals(again.rename(saved.name))


@pytest.mark.xfail(reason="Plan problem 7, week 2: the data has no Dates for Filing")
def test_both_tables_are_present(bulletins):
    assert set(bulletins["table_type"]) == {"FAD", "DFF"}
