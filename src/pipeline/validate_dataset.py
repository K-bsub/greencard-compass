"""
Dataset validation and cleaning for bulletin_timeseries.csv.

Checks for:
  - Expected categories and countries present
  - No duplicate (table_type, category, chargeability, bulletin_year, bulletin_month) keys
  - Priority dates within plausible range
  - No large unexplained gaps in the time series
  - delta_days outliers (likely parse errors)
  - Coverage summary by category/country

Produces a cleaned CSV and prints a validation report.

Usage:
    python -m src.pipeline.validate_dataset [--input ...] [--output ...]
"""

import argparse
import logging
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_INPUT = Path("data/processed/bulletin_timeseries.csv")
DEFAULT_OUTPUT = Path("data/processed/bulletin_timeseries.csv")  # overwrite in place

# All codes we expect to see once the full dataset is built
EXPECTED_CATEGORIES = {
    "EB1", "EB2", "EB3S", "EB3O", "EB4", "EB5U",
    "F1", "F2A", "F2B", "F3", "F4",
}
EXPECTED_COUNTRIES = {"ROW", "CHN", "IND", "MEX", "PHL"}

# Priority dates outside this range are almost certainly parse errors
MIN_PRIORITY_DATE = pd.Timestamp("1970-01-01")
MAX_PRIORITY_DATE = pd.Timestamp("2030-01-01")

# delta_days beyond this magnitude are flagged as suspicious
DELTA_OUTLIER_THRESHOLD = 365 * 3  # 3 years in one month = very suspicious


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=False)
    df["priority_date"] = pd.to_datetime(df["priority_date"], errors="coerce")
    for col in ("is_current", "is_unavailable"):
        if col in df.columns:
            df[col] = df[col].astype(bool)
    return df


def check_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    key = ["table_type", "category", "chargeability", "bulletin_year", "bulletin_month"]
    dupes = df[df.duplicated(subset=key, keep=False)]
    if not dupes.empty:
        logger.warning("Found %d duplicate rows — keeping first occurrence", len(dupes))
        df = df.drop_duplicates(subset=key, keep="first")
    else:
        logger.info("✓ No duplicate keys")
    return df


def check_date_range(df: pd.DataFrame) -> pd.DataFrame:
    bad = df["priority_date"].notna() & (
        (df["priority_date"] < MIN_PRIORITY_DATE) |
        (df["priority_date"] > MAX_PRIORITY_DATE)
    )
    if bad.any():
        logger.warning("Clamping %d out-of-range priority dates to NaT", bad.sum())
        df.loc[bad, "priority_date"] = pd.NaT
        df.loc[bad, "is_unavailable"] = True
    else:
        logger.info("✓ All priority dates within plausible range")
    return df


def check_delta_outliers(df: pd.DataFrame) -> None:
    if "delta_days" not in df.columns:
        return
    outliers = df["delta_days"].abs() > DELTA_OUTLIER_THRESHOLD
    n = int(outliers.sum())
    if n:
        logger.warning(
            "%d delta_days outliers (|delta| > %d days):", n, DELTA_OUTLIER_THRESHOLD
        )
        cols = ["bulletin_year", "bulletin_month", "table_type", "category",
                "chargeability", "priority_date", "delta_days"]
        print(df.loc[outliers, [c for c in cols if c in df.columns]].to_string(index=False))
    else:
        logger.info("✓ No delta_days outliers")


def check_time_gaps(df: pd.DataFrame) -> None:
    """Warn about series with gaps of more than 3 consecutive missing months."""
    key_cols = ["table_type", "category", "chargeability"]
    for key, group in df.groupby(key_cols):
        group = group.sort_values(["bulletin_year", "bulletin_month"])
        # Build a month index
        group["month_idx"] = group["bulletin_year"] * 12 + group["bulletin_month"]
        gaps = group["month_idx"].diff()
        big_gaps = gaps[gaps > 4]  # >3 missing months
        if not big_gaps.empty:
            for idx in big_gaps.index:
                prev_idx = group.index.get_loc(idx) - 1
                prev_row = group.iloc[prev_idx]
                curr_row = group.loc[idx]
                logger.warning(
                    "Gap of %d months in %s between %d/%02d and %d/%02d",
                    int(gaps[idx]) - 1,
                    key,
                    int(prev_row["bulletin_year"]), int(prev_row["bulletin_month"]),
                    int(curr_row["bulletin_year"]), int(curr_row["bulletin_month"]),
                )


def coverage_report(df: pd.DataFrame) -> None:
    """Print a summary of how many months of data exist per series."""
    print("\n=== Coverage Report ===")
    key_cols = ["table_type", "category", "chargeability"]
    summary = (
        df.groupby(key_cols)
        .agg(
            months=("bulletin_month", "count"),
            first_bulletin=("bulletin_year", "min"),
            last_bulletin=("bulletin_year", "max"),
            pct_current=("is_current", "mean"),
            pct_unavailable=("is_unavailable", "mean"),
        )
        .reset_index()
    )
    summary["pct_current"] = (summary["pct_current"] * 100).round(1)
    summary["pct_unavailable"] = (summary["pct_unavailable"] * 100).round(1)
    print(summary.to_string(index=False))

    # Missing expected series
    present = set(zip(df["category"], df["chargeability"]))
    for cat in EXPECTED_CATEGORIES:
        for cty in EXPECTED_COUNTRIES:
            if (cat, cty) not in present:
                logger.warning("Missing series: %s / %s", cat, cty)


def validate_and_clean(input_path: Path, output_path: Path) -> pd.DataFrame:
    logger.info("Loading %s ...", input_path)
    df = load(input_path)
    logger.info("Loaded %d rows", len(df))

    df = check_duplicates(df)
    df = check_date_range(df)
    check_delta_outliers(df)
    check_time_gaps(df)
    coverage_report(df)

    # Recompute delta_days after any cleaning (priority_date may have changed)
    from src.pipeline.build_dataset import compute_delta_days
    df["priority_date"] = df["priority_date"].dt.date  # back to date objects
    df = compute_delta_days(df)

    df.to_csv(output_path, index=False)
    logger.info("Cleaned dataset written to %s (%d rows)", output_path, len(df))
    return df


def main():
    ap = argparse.ArgumentParser(description="Validate and clean bulletin_timeseries.csv")
    ap.add_argument("--input", default=str(DEFAULT_INPUT))
    ap.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = ap.parse_args()

    validate_and_clean(Path(args.input), Path(args.output))


if __name__ == "__main__":
    main()
