"""
Feature engineering pipeline for GreenCard Compass Phase 2 models.

Merges all data sources into a single feature matrix:
  1. Visa Bulletin timeseries  (data/processed/bulletin_timeseries.csv)
  2. USCIS I-485 inventory     (data/processed/uscis_inventory.csv)     [optional]
  3. FRED macroeconomic data   (data/processed/fred_data.csv)           [optional]
  4. Political context         (data/raw/political_context/political_context.csv)

Output: data/processed/features.csv

Each row in the feature matrix corresponds to one
(bulletin_year, bulletin_month, table_type, category, chargeability) observation,
augmented with contextual and demand-side features.

Usage:
    python -m src.pipeline.build_features
    python -m src.pipeline.build_features --output data/processed/features.csv
    python -m src.pipeline.build_features --no-uscis --no-fred
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default paths
# ---------------------------------------------------------------------------

TIMESERIES_PATH = Path("data/processed/bulletin_timeseries.csv")
USCIS_PATH      = Path("data/processed/uscis_inventory.csv")
FRED_PATH       = Path("data/processed/fred_data.csv")
POLITICAL_PATH  = Path("data/raw/political_context/political_context.csv")
OUTPUT_PATH     = Path("data/processed/features.csv")

# Key columns that uniquely identify one series observation
_OBS_KEY = ["bulletin_year", "bulletin_month", "table_type", "category", "chargeability"]

# Columns carried through from the raw timeseries
_TIMESERIES_KEEP = [
    "bulletin_year", "bulletin_month",
    "fiscal_year", "fiscal_month",
    "table_type", "category", "chargeability",
    "priority_date", "is_current", "is_unavailable",
    "delta_days",
]


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def _load_timeseries(path: Path) -> pd.DataFrame:
    """Load and lightly validate bulletin_timeseries.csv."""
    if not path.exists():
        raise FileNotFoundError(
            f"Bulletin timeseries not found: {path}\n"
            "Run: python -m src.pipeline.load_bulletins --accept-changes"
        )
    df = pd.read_csv(path)
    df["priority_date"] = pd.to_datetime(df["priority_date"], errors="coerce").dt.date

    # Boolean columns may be stored as True/False strings
    for col in ("is_current", "is_unavailable"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.lower().map(
                {"true": True, "false": False, "1": True, "0": False}
            ).fillna(False)

    logger.info("Loaded timeseries: %d rows", len(df))
    return df


def _load_uscis(path: Path) -> Optional[pd.DataFrame]:
    """Load USCIS I-485 inventory CSV. Returns None if file absent."""
    if not path.exists():
        logger.warning("USCIS inventory not found at %s — demand features will be omitted.", path)
        return None
    df = pd.read_csv(path)
    logger.info("Loaded USCIS inventory: %d rows", len(df))
    return df


def _load_fred(path: Path) -> Optional[pd.DataFrame]:
    """Load FRED macroeconomic CSV. Returns None if file absent."""
    if not path.exists():
        logger.warning("FRED data not found at %s — macro features will be omitted.", path)
        return None
    df = pd.read_csv(path)
    logger.info("Loaded FRED data: %d rows", len(df))
    return df


def _load_political(path: Path) -> pd.DataFrame:
    """Load political context CSV."""
    if not path.exists():
        raise FileNotFoundError(
            f"Political context CSV not found: {path}\n"
            "Run: python -m src.pipeline.build_political_context"
        )
    df = pd.read_csv(path)
    for col in ("eo_restrictive", "gov_shutdown"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.lower().map(
                {"true": True, "false": False, "1": True, "0": False}
            ).fillna(False)
    logger.info("Loaded political context: %d rows", len(df))
    return df


# ---------------------------------------------------------------------------
# USCIS feature engineering
# ---------------------------------------------------------------------------

def _build_uscis_features(uscis: pd.DataFrame) -> pd.DataFrame:
    """
    Convert quarterly I-485 inventory to monthly-frequency features for merging.

    Strategy: forward-fill each FY quarter across the 3 calendar months it covers.
    Returns a DataFrame with columns:
        year, month, category, chargeability,
        pending_count, pending_count_lag1q  (same series shifted 1 quarter)
    """
    if uscis.empty:
        return pd.DataFrame()

    # Map fiscal quarter to the calendar months it spans
    # FY quarter 1 = Oct-Dec, Q2 = Jan-Mar, Q3 = Apr-Jun, Q4 = Jul-Sep
    def _fq_to_months(fy: int, fq: int) -> list[tuple[int, int]]:
        """Return list of (calendar_year, calendar_month) for each month in FY quarter."""
        # FY1 (Oct-Dec of prior calendar year), FY2 (Jan-Mar of FY year), etc.
        fy_quarter_starts = {
            1: (fy - 1, 10),
            2: (fy, 1),
            3: (fy, 4),
            4: (fy, 7),
        }
        if fq not in fy_quarter_starts:
            return []
        start_year, start_month = fy_quarter_starts[fq]
        months = []
        for offset in range(3):
            m = start_month + offset
            y = start_year
            if m > 12:
                m -= 12
                y += 1
            months.append((y, m))
        return months

    records: list[dict] = []
    for _, row in uscis.iterrows():
        fy = row.get("fiscal_year")
        fq = row.get("fiscal_quarter")
        if pd.isna(fy) or pd.isna(fq):
            continue
        for cal_year, cal_month in _fq_to_months(int(fy), int(fq)):
            records.append(
                {
                    "year": cal_year,
                    "month": cal_month,
                    "category": row["category"],
                    "chargeability": row["chargeability"],
                    "pending_count": row["pending_count"],
                }
            )

    if not records:
        return pd.DataFrame()

    monthly = (
        pd.DataFrame(records)
        .drop_duplicates(subset=["year", "month", "category", "chargeability"])
        .sort_values(["category", "chargeability", "year", "month"])
        .reset_index(drop=True)
    )

    # Lag 1 quarter (3 months) for use as a predictor (avoids look-ahead)
    monthly = monthly.sort_values(["category", "chargeability", "year", "month"])
    monthly["pending_count_lag1q"] = (
        monthly.groupby(["category", "chargeability"])["pending_count"]
        .shift(3)
    )

    return monthly


# ---------------------------------------------------------------------------
# Timeseries feature engineering
# ---------------------------------------------------------------------------

def _engineer_timeseries_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add engineered features derived from the bulletin timeseries itself.

    Features added:
        priority_date_int       : priority_date as integer (days since 1900-01-01)
        delta_days_lag1         : delta_days shifted 1 month (prior month's advance)
        delta_days_lag2         : delta_days shifted 2 months
        rolling_delta_3m        : 3-month rolling mean of delta_days (per series)
        rolling_delta_12m       : 12-month rolling mean of delta_days (per series)
        retrogression_flag      : 1 if delta_days < 0 else 0
        consecutive_retrogressions : count of consecutive months with delta_days < 0
        months_since_retrogression : months since last retrogression event
        pct_current             : rolling 12m share of months where series was Current
    """
    df = df.sort_values(_OBS_KEY).copy()

    # ── Priority date as integer ──────────────────────────────────────────
    def _date_to_int(d) -> Optional[int]:
        if d is None or (isinstance(d, float) and np.isnan(d)):
            return None
        try:
            from datetime import date as _date
            epoch = _date(1900, 1, 1)
            if hasattr(d, "toordinal"):
                return (d - epoch).days
            return None
        except Exception:
            return None

    df["priority_date_int"] = df["priority_date"].apply(_date_to_int).astype("Int64")

    # ── Delta-day lags and rolling stats (per series) ─────────────────────
    _KEY = ["table_type", "category", "chargeability"]

    def _series_features(grp: pd.DataFrame) -> pd.DataFrame:
        grp = grp.sort_values(["bulletin_year", "bulletin_month"]).copy()
        d = grp["delta_days"].astype(float)

        grp["delta_days_lag1"]   = d.shift(1)
        grp["delta_days_lag2"]   = d.shift(2)
        grp["rolling_delta_3m"]  = d.shift(1).rolling(3, min_periods=1).mean()
        grp["rolling_delta_12m"] = d.shift(1).rolling(12, min_periods=3).mean()

        grp["retrogression_flag"] = (d < 0).astype("Int64")

        # Consecutive retrogressions
        consec = []
        count = 0
        for v in (d < 0):
            if v:
                count += 1
            else:
                count = 0
            consec.append(count)
        grp["consecutive_retrogressions"] = consec

        # Months since last retrogression
        msr = []
        since = np.nan
        for v in (d < 0):
            if v:
                since = 0
            elif not np.isnan(since):  # type: ignore[arg-type]
                since += 1
            msr.append(since)
        grp["months_since_retrogression"] = msr

        # Rolling 12m pct_current
        is_current = grp["is_current"].astype(float)
        grp["pct_current_12m"] = is_current.shift(1).rolling(12, min_periods=1).mean()

        return grp

    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        df = (
            df.groupby(_KEY, group_keys=False)
            .apply(_series_features)
            .reset_index(drop=True)
        )

    return df


# ---------------------------------------------------------------------------
# Political context features
# ---------------------------------------------------------------------------

def _build_political_features(political: pd.DataFrame) -> pd.DataFrame:
    """
    One-hot / binary encode political context for merging on (year, month).

    Adds:
        wh_party_R          : 1 if Republican White House, 0 if Democratic
        senate_R            : 1 if Republican Senate majority
        house_R             : 1 if Republican House majority
        unified_R           : 1 if WH + Senate + House all Republican
        unified_D           : 1 if WH + Senate + House all Democratic
        divided_govt        : 1 if WH party ≠ at least one chamber majority party
        eo_restrictive      : (pass through as int 0/1)
        gov_shutdown        : (pass through as int 0/1)
    """
    df = political[["year", "month", "wh_party", "senate_majority", "house_majority",
                    "eo_restrictive", "gov_shutdown"]].copy()

    df["wh_party_R"]   = (df["wh_party"] == "R").astype(int)
    df["senate_R"]     = (df["senate_majority"] == "R").astype(int)
    df["house_R"]      = (df["house_majority"] == "R").astype(int)
    df["unified_R"]    = ((df["wh_party"] == "R") & (df["senate_majority"] == "R") & (df["house_majority"] == "R")).astype(int)
    df["unified_D"]    = ((df["wh_party"] == "D") & (df["senate_majority"] == "D") & (df["house_majority"] == "D")).astype(int)
    df["divided_govt"] = (
        (df["wh_party"] != df["senate_majority"]) | (df["wh_party"] != df["house_majority"])
    ).astype(int)
    df["eo_restrictive"] = df["eo_restrictive"].astype(int)
    df["gov_shutdown"]   = df["gov_shutdown"].astype(int)

    return df.drop(columns=["wh_party", "senate_majority", "house_majority"])


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def build_features(
    timeseries_path: Path = TIMESERIES_PATH,
    uscis_path: Path = USCIS_PATH,
    fred_path: Path = FRED_PATH,
    political_path: Path = POLITICAL_PATH,
    output_path: Path = OUTPUT_PATH,
    include_uscis: bool = True,
    include_fred: bool = True,
) -> pd.DataFrame:
    """
    Merge all data sources and produce a feature matrix.
    Returns the DataFrame; also saves to *output_path*.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # ── Load sources ─────────────────────────────────────────────────────
    ts       = _load_timeseries(timeseries_path)
    uscis    = _load_uscis(uscis_path) if include_uscis else None
    fred     = _load_fred(fred_path)   if include_fred  else None
    political = _load_political(political_path)

    # ── Engineer timeseries features ─────────────────────────────────────
    logger.info("Engineering timeseries features...")
    df = _engineer_timeseries_features(ts[_TIMESERIES_KEEP].copy())

    # ── Merge political context (on calendar year + month) ────────────────
    logger.info("Merging political context features...")
    pol_features = _build_political_features(political)
    df = df.merge(
        pol_features,
        left_on=["bulletin_year", "bulletin_month"],
        right_on=["year", "month"],
        how="left",
    )
    # merge added year/month cols from political; rename if needed
    if "year" in df.columns and "year" != "bulletin_year":
        df = df.drop(columns=["year", "month"], errors="ignore")

    # Fix: the merge above used how="left" with left_on/right_on; clean duplicate cols
    for extra in ["year", "month"]:
        if extra in df.columns:
            df = df.drop(columns=[extra])

    # ── Merge FRED macroeconomic features ─────────────────────────────────
    if fred is not None and not fred.empty:
        logger.info("Merging FRED macroeconomic features...")
        fred_cols = [c for c in fred.columns]  # all columns including year, month
        df = df.merge(
            fred,
            left_on=["bulletin_year", "bulletin_month"],
            right_on=["year", "month"],
            how="left",
        )
        for extra in ["year", "month"]:
            if extra in df.columns:
                df = df.drop(columns=[extra])

    # ── Merge USCIS inventory features ────────────────────────────────────
    if uscis is not None and not uscis.empty:
        logger.info("Merging USCIS I-485 inventory features...")
        uscis_features = _build_uscis_features(uscis)
        if not uscis_features.empty:
            df = df.merge(
                uscis_features,
                left_on=["bulletin_year", "bulletin_month", "category", "chargeability"],
                right_on=["year", "month", "category", "chargeability"],
                how="left",
            )
            for extra in ["year", "month"]:
                if extra in df.columns:
                    df = df.drop(columns=[extra])

    # ── Final sort and save ───────────────────────────────────────────────
    df = df.sort_values(_OBS_KEY).reset_index(drop=True)
    df.to_csv(output_path, index=False)

    n_cols = len(df.columns)
    n_features = n_cols - len(_TIMESERIES_KEEP)
    logger.info(
        "Feature matrix: %d rows x %d cols (%d engineered features) -> %s",
        len(df), n_cols, n_features, output_path,
    )
    return df


# ---------------------------------------------------------------------------
# Summary / diagnostics
# ---------------------------------------------------------------------------

def print_feature_summary(df: pd.DataFrame) -> None:
    """Print a quick summary of the feature matrix."""
    print(f"\nFeature matrix: {len(df):,} rows x {len(df.columns)} columns")

    id_cols = set(_TIMESERIES_KEEP)
    feature_cols = [c for c in df.columns if c not in id_cols]
    print(f"  Core timeseries columns : {len(id_cols)}")
    print(f"  Engineered feature cols : {len(feature_cols)}")
    print(f"\n  Feature columns:")
    for col in feature_cols:
        n_miss = int(df[col].isna().sum())
        pct    = 100 * n_miss / max(len(df), 1)
        dtype  = str(df[col].dtype)
        print(f"    {col:<45} dtype={dtype:<10} missing={n_miss} ({pct:.0f}%)")

    print(f"\n  Series coverage: {df['table_type'].unique().tolist()}")
    print(f"  Categories     : {sorted(df['category'].unique().tolist())}")
    print(f"  Countries      : {sorted(df['chargeability'].unique().tolist())}")
    yr_range = f"{df['bulletin_year'].min()}–{df['bulletin_year'].max()}"
    print(f"  Bulletin years : {yr_range}")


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
        description="Build the Phase 2 feature matrix for GreenCard Compass models."
    )
    ap.add_argument("--timeseries", default=str(TIMESERIES_PATH))
    ap.add_argument("--uscis",      default=str(USCIS_PATH))
    ap.add_argument("--fred",       default=str(FRED_PATH))
    ap.add_argument("--political",  default=str(POLITICAL_PATH))
    ap.add_argument("--output",     default=str(OUTPUT_PATH))
    ap.add_argument("--no-uscis",   action="store_false", dest="include_uscis",
                    help="Skip USCIS inventory merge even if file exists.")
    ap.add_argument("--no-fred",    action="store_false", dest="include_fred",
                    help="Skip FRED data merge even if file exists.")
    ap.set_defaults(include_uscis=True, include_fred=True)
    args = ap.parse_args()

    df = build_features(
        timeseries_path=Path(args.timeseries),
        uscis_path=Path(args.uscis),
        fred_path=Path(args.fred),
        political_path=Path(args.political),
        output_path=Path(args.output),
        include_uscis=args.include_uscis,
        include_fred=args.include_fred,
    )
    print_feature_summary(df)
