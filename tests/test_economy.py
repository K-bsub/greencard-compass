import pandas as pd
import pytest

from src.pipeline.economy import OUTPUT, known


def series(values, start, step):
    return pd.Series(values, pd.date_range(start, periods=len(values), freq=step), dtype=float)


def test_latest_numbers():
    row = known(pd.Timestamp("2026-06-01"), series([4.0] * 12 + [4.5], "2025-04-01", "MS"), series([100, 101], "2025-10-01", "QS"))
    assert (row["unemployment"], row["unemployment_change"], row["growth"]) == (4.5, 0.5, 4.1)


def test_a_month_that_was_never_measured():
    rate = series([4.4, 4.3, None, 4.5] + [4.6] * 8 + [None, 4.1], "2025-08-01", "MS")
    assert known(pd.Timestamp("2026-10-01"), rate[:"2026-10-01"].drop(pd.Timestamp("2026-08-01")),
                 series([100, 101], "2026-01-01", "QS"))["unemployment_change"] == -0.2
    late = series([4.3, None] + [4.5] * 11 + [4.1], "2025-09-01", "MS")
    assert known(pd.Timestamp("2026-12-01"), late[:"2026-10-01"], series([100, 101], "2026-04-01", "QS"))["unemployment_change"] == -0.2


def test_a_number_from_the_future_is_an_error():
    with pytest.raises(ValueError):
        known(pd.Timestamp("2026-06-01"), series([4.0] * 15, "2025-04-01", "MS"), series([100, 101], "2025-10-01", "QS"))


def test_every_month_is_there():
    table = pd.read_csv(OUTPUT, parse_dates=["day"])
    assert table["day"].tolist() == list(pd.date_range("1992-01-01", table["day"].max(), freq="MS"))
    assert table.notna().all().all()
