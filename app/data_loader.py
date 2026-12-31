"""
Shared data loading and model caching for the Streamlit app.

Streamlit's @st.cache_data / @st.cache_resource decorators ensure that the
dataset and models are loaded only once per session (and shared across pages).
"""

from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

TIMESERIES_PATH = Path("data/processed/bulletin_timeseries.csv")

# Human-readable labels for the UI dropdowns
CATEGORY_LABELS: dict[str, str] = {
    "EB1":  "EB-1 (Priority Workers)",
    "EB2":  "EB-2 (Advanced Degree / Exceptional Ability)",
    "EB3S": "EB-3 Skilled Workers & Professionals",
    "EB3O": "EB-3 Other Workers",
    "EB4":  "EB-4 Special Immigrants",
    "EB5U": "EB-5 Unreserved",
    "EB5R": "EB-5 Rural Set-Aside",
    "EB5HU":"EB-5 High Unemployment Set-Aside",
    "EB5I": "EB-5 Infrastructure Set-Aside",
    "F1":   "F-1 Unmarried Sons/Daughters of US Citizens",
    "F2A":  "F-2A Spouses & Children of LPRs",
    "F2B":  "F-2B Unmarried Sons/Daughters (21+) of LPRs",
    "F3":   "F-3 Married Sons/Daughters of US Citizens",
    "F4":   "F-4 Brothers/Sisters of US Citizens",
}

CHARGEABILITY_LABELS: dict[str, str] = {
    "ROW": "All Countries (Rest of World)",
    "IND": "India",
    "CHN": "China (mainland-born)",
    "MEX": "Mexico",
    "PHL": "Philippines",
}

TABLE_TYPE_LABELS: dict[str, str] = {
    "FAD": "Final Action Dates (Table A)",
    "DFF": "Dates for Filing (Table B)",
}


@st.cache_data(ttl=3600, show_spinner="Loading visa bulletin data...")
def load_timeseries() -> Optional[pd.DataFrame]:
    """
    Load bulletin_timeseries.csv and return a cleaned DataFrame.
    Returns None if the file doesn't exist yet.
    """
    if not TIMESERIES_PATH.exists():
        return None

    df = pd.read_csv(TIMESERIES_PATH, parse_dates=False)

    # Coerce priority_date to datetime.date (stored as string in CSV)
    df["priority_date"] = pd.to_datetime(df["priority_date"], errors="coerce").dt.date

    # Ensure boolean columns are actual booleans
    for col in ("is_current", "is_unavailable"):
        if col in df.columns:
            df[col] = df[col].astype(bool)

    return df


@st.cache_resource(show_spinner="Fitting forecast models...")
def load_models(window: int = 36, horizon: int = 24):
    """
    Fit RollingOLS models on the current dataset.
    Returns an empty dict if no data is available.
    """
    df = load_timeseries()
    if df is None or df.empty:
        return {}

    from src.models.baseline_ols import fit_all_series
    return fit_all_series(df, window=window, horizon=horizon)


def get_series(
    df: pd.DataFrame,
    table_type: str,
    category: str,
    chargeability: str,
) -> pd.DataFrame:
    """Filter the full DataFrame to one (table_type, category, chargeability) series."""
    mask = (
        (df["table_type"] == table_type) &
        (df["category"] == category) &
        (df["chargeability"] == chargeability)
    )
    return df[mask].sort_values(["bulletin_year", "bulletin_month"]).reset_index(drop=True)
