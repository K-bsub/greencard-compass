"""The current OLS forecast."""

from datetime import date, timedelta

import pandas as pd
import pytest

from src.models.baseline_ols import RollingOLSModel
from src.utils.date_utils import calendar_to_fiscal


def steady_series(months=36, days=30):
    rows = []
    for i in range(months):
        year, month = 2023 + i // 12, i % 12 + 1
        rows.append({
            "bulletin_year": year, "bulletin_month": month,
            "fiscal_month": calendar_to_fiscal(year, month)[1],
            "priority_date": date(2015, 1, 1) + timedelta(days=days * i),
            "is_current": False, "is_unavailable": False,
        })
    return pd.DataFrame(rows)


def test_steady_movement_continues():
    model = RollingOLSModel().fit(steady_series())
    forecast = model.predict(12)
    assert model.slope == pytest.approx(30)
    assert (forecast["forecast_year"][0], forecast["forecast_month"][0]) == (2026, 1)
    assert forecast["predicted_date"][11] == date(2015, 1, 1) + timedelta(days=30 * 47)


def test_no_forecast_from_too_little_data():
    assert RollingOLSModel().fit(steady_series(months=3)).predict(12).empty


@pytest.mark.xfail(reason="Plan problem 3, week 10: forecasts ignore the latest cutoff")
def test_forecasts_start_near_the_latest_cutoff(bulletins):
    far = []
    for name, series in bulletins.groupby(["table_type", "category", "chargeability"]):
        latest = series.sort_values(["bulletin_year", "bulletin_month"])["priority_date"].iloc[-1]
        forecast = RollingOLSModel().fit(series).predict(1)
        if pd.notna(latest) and len(forecast) and abs((forecast["predicted_date"][0] - latest).days) > 60:
            far.append(name)
    assert not far, f"{len(far)} series"
