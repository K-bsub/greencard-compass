"""
Fetch macroeconomic context features from the Federal Reserve Economic Data (FRED) API.

Fetches the following series and aligns to monthly frequency:
  - UNRATE            : Civilian unemployment rate (%, monthly)
  - A191RL1Q225SBEA   : Real GDP growth rate, QoQ annualized (%, quarterly → monthly via ffill)
  - USREC             : NBER recession indicator (0/1, monthly)

Requires a free FRED API key (https://fred.stlouisfed.org/docs/api/api_key.html).
Set it via environment variable FRED_API_KEY or pass --api-key.

Usage:
    python -m src.pipeline.fetch_fred_data
    python -m src.pipeline.fetch_fred_data --api-key YOUR_KEY
    python -m src.pipeline.fetch_fred_data --output data/processed/fred_data.csv
"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

OUTPUT_PATH = Path("data/processed/fred_data.csv")

# Earliest date of modern visa bulletin history
START_DATE = "1992-01-01"

# Series definitions
FRED_SERIES: list[dict] = [
    {
        "series_id": "UNRATE",
        "column": "unemployment_rate",
        "description": "Civilian unemployment rate (%)",
        "frequency": "M",   # already monthly
        "add_lag": True,    # also store 1-month lag as predictor feature
    },
    {
        "series_id": "A191RL1Q225SBEA",
        "column": "gdp_growth_qoq",
        "description": "Real GDP growth rate, QoQ annualized (%)",
        "frequency": "Q",   # quarterly → forward-filled to monthly
        "add_lag": True,
    },
    {
        "series_id": "USREC",
        "column": "recession_indicator",
        "description": "NBER recession indicator (0 = expansion, 1 = recession)",
        "frequency": "M",
        "add_lag": False,   # NBER dates are backward-looking; no lag needed
    },
]


# ---------------------------------------------------------------------------
# FRED helpers
# ---------------------------------------------------------------------------

def _get_fred(api_key: str):
    """Return an initialised fredapi.Fred instance."""
    try:
        from fredapi import Fred  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "fredapi is required: pip install fredapi"
        ) from exc
    return Fred(api_key=api_key)


def _fetch_series(series_id: str, api_key: str, start_date: str) -> pd.Series:
    """Fetch one FRED series. Returns pd.Series with DatetimeIndex."""
    fred = _get_fred(api_key)
    logger.info("Fetching FRED series: %s", series_id)
    data = fred.get_series(series_id, observation_start=start_date)
    data.name = series_id
    logger.info(
        "  → %d observations  %s – %s",
        len(data),
        data.index.min().date(),
        data.index.max().date(),
    )
    return data


# ---------------------------------------------------------------------------
# Resampling / alignment
# ---------------------------------------------------------------------------

def _to_monthly(series: pd.Series, frequency: str) -> pd.Series:
    """
    Normalise a FRED series to month-start frequency.

    - Monthly series  → resample to MS (first obs within month).
    - Quarterly series → resample to MS then forward-fill so every month
      inherits the most recent quarter's value.
    """
    if frequency == "Q":
        return series.resample("MS").ffill()
    else:
        return series.resample("MS").first()


def _lag(series: pd.Series, months: int = 1) -> pd.Series:
    """Shift series forward by *months* periods (positive = look back in time)."""
    return series.shift(months, freq="MS")


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def fetch_fred_data(
    api_key: Optional[str] = None,
    output_path: Path = OUTPUT_PATH,
    start_date: str = START_DATE,
) -> pd.DataFrame:
    """
    Fetch all configured FRED series, align to monthly frequency, apply lags,
    and return a tidy DataFrame with one row per (year, month).

    Saves the result to *output_path* as CSV.

    Parameters
    ----------
    api_key:
        FRED API key. If None, falls back to FRED_API_KEY environment variable.
    output_path:
        Destination CSV path.
    start_date:
        Earliest date to request from FRED (ISO format: YYYY-MM-DD).
    """
    # Resolve API key
    if not api_key:
        api_key = os.environ.get("FRED_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "A FRED API key is required.\n"
            "  Option 1: set environment variable FRED_API_KEY=<your_key>\n"
            "  Option 2: pass --api-key <your_key>\n"
            "  Free key: https://fred.stlouisfed.org/docs/api/api_key.html"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Build the target monthly DatetimeIndex (month-start)
    idx = pd.date_range(start=start_date, end=pd.Timestamp.today(), freq="MS", name="date")
    result = pd.DataFrame(index=idx)

    for spec in FRED_SERIES:
        series_id: str = spec["series_id"]
        col: str = spec["column"]
        freq: str = spec["frequency"]
        add_lag: bool = spec["add_lag"]

        try:
            raw = _fetch_series(series_id, api_key, start_date)
        except Exception as exc:
            logger.warning("Failed to fetch %s: %s — column will be NaN.", series_id, exc)
            result[col] = float("nan")
            if add_lag:
                result[f"{col}_lag1"] = float("nan")
            continue

        monthly = _to_monthly(raw, freq)

        result[col] = monthly.reindex(idx)

        if add_lag:
            result[f"{col}_lag1"] = _lag(monthly).reindex(idx)

    # Add calendar columns
    result.insert(0, "month", result.index.month)
    result.insert(0, "year", result.index.year)
    result = result.reset_index(drop=True)

    # Drop rows where ALL economic variables are NaN
    econ_cols = [c for c in result.columns if c not in ("year", "month")]
    result = result.dropna(subset=econ_cols, how="all").reset_index(drop=True)

    result.to_csv(output_path, index=False)
    logger.info(
        "Saved %d monthly rows (%d–%d) → %s",
        len(result),
        int(result["year"].min()),
        int(result["year"].max()),
        output_path,
    )
    return result


# ---------------------------------------------------------------------------
# Summary / diagnostics
# ---------------------------------------------------------------------------

def print_summary(df: pd.DataFrame) -> None:
    """Print a human-readable summary of the fetched FRED data."""
    yr_min, mo_min = int(df["year"].min()), int(df["month"].min())
    yr_max, mo_max = int(df["year"].max()), int(df["month"].max())
    print(f"\nFRED data: {len(df)} monthly rows  ({yr_min}-{mo_min:02d} → {yr_max}-{mo_max:02d})")
    print()

    float_cols = df.select_dtypes("float").columns
    for col in df.columns:
        if col in ("year", "month"):
            continue
        n_missing = int(df[col].isna().sum())
        pct = 100 * n_missing / max(len(df), 1)
        if col in float_cols:
            print(
                f"  {col:<40}  mean={df[col].mean():7.2f}  "
                f"min={df[col].min():7.2f}  max={df[col].max():7.2f}  "
                f"missing={n_missing} ({pct:.0f}%)"
            )
        else:
            print(f"  {col:<40}  missing={n_missing} ({pct:.0f}%)")

    print()
    print(df.head(6).to_string(index=False))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    ap = argparse.ArgumentParser(
        description="Fetch macroeconomic context features from the FRED API."
    )
    ap.add_argument(
        "--api-key", default="",
        help="FRED API key (or set env var FRED_API_KEY).",
    )
    ap.add_argument(
        "--output", default=str(OUTPUT_PATH),
        help=f"Output CSV path (default: {OUTPUT_PATH})",
    )
    ap.add_argument(
        "--start-date", default=START_DATE,
        help=f"Earliest date to fetch from FRED (default: {START_DATE})",
    )
    args = ap.parse_args()

    df = fetch_fred_data(
        api_key=args.api_key or None,
        output_path=Path(args.output),
        start_date=args.start_date,
    )
    print_summary(df)
