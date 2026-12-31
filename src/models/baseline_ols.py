"""
Rolling OLS Baseline Model

For each (table_type, category, chargeability) series, fits an ordinary
least-squares regression of priority_date over time and extrapolates forward
to produce point forecasts with 90 % confidence intervals.

Model spec (from docs/methodology.md):
    priority_date_int = alpha + beta*t + gamma*fiscal_month + epsilon

where:
    t            = integer month index within the rolling window (0, 1, 2, …)
    fiscal_month = 1 (October) … 12 (September) — captures annual FY cycle

All "Current" and "Unavailable" rows are excluded from fitting; a series
that is currently "Current" gets a special forecast label.
"""

import logging
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd
from statsmodels.regression.linear_model import OLS
from statsmodels.tools import add_constant

from src.utils.date_utils import calendar_to_fiscal, date_to_int, int_to_date

logger = logging.getLogger(__name__)

DEFAULT_WINDOW = 36   # months of history used for the rolling regression
DEFAULT_HORIZON = 24  # months ahead to forecast


# ---------------------------------------------------------------------------
# Single-series model
# ---------------------------------------------------------------------------

class RollingOLSModel:
    """
    Rolling OLS regression for one (table_type, category, chargeability) series.

    Attributes after fit():
        slope        – estimated days of advancement per calendar month (beta)
        r_squared    – in-sample R² of the fit
        is_current   – True if the most recent observation was "Current"
        is_unavailable – True if the most recent observation was "Unavailable"
    """

    def __init__(self, window: int = DEFAULT_WINDOW, horizon: int = DEFAULT_HORIZON):
        self.window = window
        self.horizon = horizon
        self._result = None
        self._last_t: Optional[float] = None
        self._last_bulletin_year: Optional[int] = None
        self._last_bulletin_month: Optional[int] = None
        self.is_current: bool = False
        self.is_unavailable: bool = False

    # ------------------------------------------------------------------
    # Fitting
    # ------------------------------------------------------------------

    def fit(self, series: pd.DataFrame) -> "RollingOLSModel":
        """
        Fit on a single-series DataFrame.

        Args:
            series: DataFrame sorted by (bulletin_year, bulletin_month) with at
                    least the columns: bulletin_year, bulletin_month, fiscal_month,
                    priority_date, is_current, is_unavailable.

        Returns:
            self (for chaining)
        """
        series = series.sort_values(["bulletin_year", "bulletin_month"])

        # Record current status from the most recent observation
        if not series.empty:
            last = series.iloc[-1]
            self.is_current = bool(last.get("is_current", False))
            self.is_unavailable = bool(last.get("is_unavailable", False))
            self._last_bulletin_year = int(last["bulletin_year"])
            self._last_bulletin_month = int(last["bulletin_month"])

        # Use only rows with a finite priority date
        valid = series[
            (~series["is_current"].astype(bool)) &
            (~series["is_unavailable"].astype(bool)) &
            (series["priority_date"].notna())
        ].copy()

        if len(valid) < 4:
            logger.debug("Too few data points (%d) for OLS fit.", len(valid))
            return self

        # Rolling window: keep the most recent `window` observations
        valid = valid.tail(self.window).reset_index(drop=True)

        # Build design matrix
        valid["t"] = valid.index.astype(float)  # time index within window
        valid["y"] = valid["priority_date"].apply(date_to_int).astype(float)

        # Include fiscal_month as a seasonal regressor if the column exists
        features = {"t": valid["t"]}
        if "fiscal_month" in valid.columns:
            features["fiscal_month"] = valid["fiscal_month"].astype(float)

        X = add_constant(pd.DataFrame(features))
        y = valid["y"]

        try:
            result = OLS(y, X).fit()
            self._result = result
            self._last_t = valid["t"].iloc[-1]
        except Exception as exc:
            logger.warning("OLS fit failed: %s", exc)

        return self

    # ------------------------------------------------------------------
    # Prediction
    # ------------------------------------------------------------------

    def predict(self, n_months: Optional[int] = None) -> pd.DataFrame:
        """
        Generate a forecast for the next n_months beyond the last data point.

        Returns a DataFrame with columns:
            forecast_year, forecast_month,
            predicted_date, ci_lower, ci_upper,
            days_per_month  (slope estimate — positive = advancement)

        Returns an empty DataFrame if the model was not successfully fitted.
        """
        if self._result is None:
            return pd.DataFrame()

        n = n_months if n_months is not None else self.horizon
        base_year = self._last_bulletin_year
        base_month = self._last_bulletin_month

        if base_year is None or base_month is None:
            return pd.DataFrame()

        # t values for future months
        last_t = self._last_t
        future_t = np.arange(last_t + 1, last_t + 1 + n)

        # Build future design matrix matching the training features
        has_fiscal = "fiscal_month" in self._result.model.exog_names

        records: list[dict] = []
        pred_dates: list[float] = []

        # Compute predicted priority_date_int for each future month
        for i, ft in enumerate(future_t):
            # Calendar month of this forecast
            total_months = base_year * 12 + (base_month - 1) + (i + 1)
            fc_year = total_months // 12
            fc_month = total_months % 12 + 1
            _, fc_fiscal_month = calendar_to_fiscal(fc_year, fc_month)

            row = {"const": 1.0, "t": ft}
            if has_fiscal:
                row["fiscal_month"] = float(fc_fiscal_month)

            params = self._result.params
            pred_int = sum(params.get(k, 0.0) * v for k, v in row.items())
            pred_dates.append(pred_int)

            records.append({
                "forecast_year": fc_year,
                "forecast_month": fc_month,
                "_pred_int": pred_int,
            })

        # Confidence intervals via OLS prediction machinery
        try:
            feature_rows = []
            for i, ft in enumerate(future_t):
                total_months = base_year * 12 + (base_month - 1) + (i + 1)
                fc_year = total_months // 12
                fc_month = total_months % 12 + 1
                _, fc_fiscal_month = calendar_to_fiscal(fc_year, fc_month)
                row = [1.0, ft] + ([float(fc_fiscal_month)] if has_fiscal else [])
                feature_rows.append(row)

            X_future = np.array(feature_rows)
            preds = self._result.get_prediction(X_future)
            pred_frame = preds.summary_frame(alpha=0.10)  # 90 % CI
            ci_lower_arr = pred_frame["mean_ci_lower"].values
            ci_upper_arr = pred_frame["mean_ci_upper"].values
        except Exception:
            # Fallback: ±6 months (~180 days)
            ci_lower_arr = np.array(pred_dates) - 180.0
            ci_upper_arr = np.array(pred_dates) + 180.0

        # Assemble output
        slope = self.slope
        output: list[dict] = []
        for i, rec in enumerate(records):
            predicted_date = int_to_date(round(rec["_pred_int"]))
            ci_lower = int_to_date(round(float(ci_lower_arr[i])))
            ci_upper = int_to_date(round(float(ci_upper_arr[i])))
            output.append({
                "forecast_year": rec["forecast_year"],
                "forecast_month": rec["forecast_month"],
                "predicted_date": predicted_date,
                "ci_lower": ci_lower,
                "ci_upper": ci_upper,
                "days_per_month": slope,
            })

        return pd.DataFrame(output)

    # ------------------------------------------------------------------
    # Convenience properties
    # ------------------------------------------------------------------

    @property
    def slope(self) -> Optional[float]:
        """Estimated days of priority date advancement per calendar month."""
        if self._result is None:
            return None
        params = self._result.params
        return float(params.get("t", np.nan))

    @property
    def r_squared(self) -> Optional[float]:
        if self._result is None:
            return None
        return float(self._result.rsquared)

    def months_until_current(self, user_priority_date: date) -> Optional[int]:
        """
        Estimate how many months until `user_priority_date` becomes current,
        based on this model's forecast.

        Returns:
            Integer number of months, or None if the model can't estimate.
        """
        forecast_df = self.predict(n_months=self.horizon)
        if forecast_df.empty:
            return None
        # Find first forecasted month where predicted_date >= user_priority_date
        for _, row in forecast_df.iterrows():
            if row["predicted_date"] is not None and row["predicted_date"] >= user_priority_date:
                return int(
                    (row["forecast_year"] - self._last_bulletin_year) * 12
                    + (row["forecast_month"] - self._last_bulletin_month)
                )
        return None  # Beyond forecast horizon


# ---------------------------------------------------------------------------
# Batch fitting
# ---------------------------------------------------------------------------

def fit_all_series(
    df: pd.DataFrame,
    window: int = DEFAULT_WINDOW,
    horizon: int = DEFAULT_HORIZON,
) -> dict[tuple, RollingOLSModel]:
    """
    Fit a RollingOLSModel for every (table_type, category, chargeability) group.

    Args:
        df:      bulletin_timeseries DataFrame.
        window:  Rolling window size in months.
        horizon: Forecast horizon in months.

    Returns:
        Dict mapping (table_type, category, chargeability) → fitted RollingOLSModel.
    """
    models: dict[tuple, RollingOLSModel] = {}
    group_cols = ["table_type", "category", "chargeability"]

    for key, group in df.groupby(group_cols):
        model = RollingOLSModel(window=window, horizon=horizon)
        model.fit(group)
        models[key] = model
        if model.slope is not None:
            logger.debug(
                "%-20s  slope=%+7.1f days/month  R²=%.3f",
                str(key),
                model.slope,
                model.r_squared or 0.0,
            )

    logger.info("Fitted %d series models", len(models))
    return models


# ---------------------------------------------------------------------------
# Convenience lookup
# ---------------------------------------------------------------------------

def get_forecast(
    models: dict[tuple, RollingOLSModel],
    table_type: str,
    category: str,
    chargeability: str,
    horizon: int = DEFAULT_HORIZON,
) -> pd.DataFrame:
    """
    Return the forecast DataFrame for one specific series.

    Args:
        models:        Dict returned by fit_all_series().
        table_type:    'FAD' or 'DFF'
        category:      e.g. 'EB2', 'F1'
        chargeability: e.g. 'IND', 'ROW'
        horizon:       Months to forecast ahead.

    Returns:
        Forecast DataFrame, or empty DataFrame if series not found.
    """
    key = (table_type, category, chargeability)
    model = models.get(key)
    if model is None:
        logger.warning("No model found for key %s", key)
        return pd.DataFrame()
    return model.predict(n_months=horizon)


def get_model(
    models: dict[tuple, RollingOLSModel],
    table_type: str,
    category: str,
    chargeability: str,
) -> Optional[RollingOLSModel]:
    """Return the fitted model for a specific series, or None."""
    return models.get((table_type, category, chargeability))
