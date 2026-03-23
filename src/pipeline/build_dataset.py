"""
Data Pipeline Orchestrator

Runs the HTML scraper and/or PDF parser, merges their outputs, computes
delta_days (month-over-month priority date advancement), deduplicates, and
writes data/processed/bulletin_timeseries.csv.

Usage:
    # Full pipeline (HTML 2015+ and PDF pre-2015):
    python -m src.pipeline.build_dataset

    # HTML only (useful when PDFs aren't downloaded yet):
    python -m src.pipeline.build_dataset --html-only --start-fy 2015

    # Specific fiscal year range:
    python -m src.pipeline.build_dataset --start-fy 2020 --end-fy 2026
"""

import argparse
import logging
from pathlib import Path
from typing import Optional

import pandas as pd

from src.pipeline.parse_pdf_bulletin import parse_all_pdfs
from src.pipeline.scrape_bulletin import scrape_all_bulletins
from src.utils.date_utils import date_to_int

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
)
logger = logging.getLogger(__name__)

PROCESSED_DIR = Path("data/processed")
OUTPUT_PATH = PROCESSED_DIR / "bulletin_timeseries.csv"

# Columns that uniquely identify a data point
_KEY_COLS = ["table_type", "category", "chargeability"]
_SORT_COLS = _KEY_COLS + ["bulletin_year", "bulletin_month"]

# Final column order matching naming-conventions.md
_OUTPUT_COLS = [
    "bulletin_year",
    "bulletin_month",
    "fiscal_year",
    "fiscal_month",
    "table_type",
    "category",
    "chargeability",
    "priority_date",
    "is_current",
    "is_unavailable",
    "delta_days",
]


# ---------------------------------------------------------------------------
# delta_days computation
# ---------------------------------------------------------------------------

def compute_delta_days(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add delta_days: how many days the priority date advanced from the prior month.

    - Positive → advancement
    - Negative → retrogression
    - NaN      → prior month had no finite priority date (was Current/Unavailable),
                  or this is the first observation in the series

    Works in-place on a copy; does not modify the input.
    """
    df = df.sort_values(_SORT_COLS).copy()

    # Convert priority_date to an integer (days since epoch) for arithmetic.
    # None / NaT rows → None (NaN in the int column).
    df["_date_int"] = df["priority_date"].apply(
        lambda d: date_to_int(d) if (d is not None and pd.notna(d)) else None
    )

    # Compute diff within each (table_type, category, chargeability) group
    df["delta_days"] = (
        df.groupby(_KEY_COLS)["_date_int"]
        .diff()
        .astype("Int64")  # pandas nullable integer (allows NaN)
    )

    df = df.drop(columns=["_date_int"])
    return df


# ---------------------------------------------------------------------------
# Main build function
# ---------------------------------------------------------------------------

def build_dataset(
    start_fy: int = 1992,
    end_fy: Optional[int] = None,
    html_only: bool = False,
    pdf_only: bool = False,
    pdf_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """
    Build the full bulletin timeseries dataset.

    Args:
        start_fy:  Earliest fiscal year to include.
        end_fy:    Latest fiscal year to include (default: current FY).
        html_only: Run only the HTML scraper (skip PDF parser).
        pdf_only:  Run only the PDF parser (skip HTML scraper).
        pdf_dir:   Directory containing PDF bulletins (default: data/raw/bulletins).

    Returns:
        DataFrame with all records and delta_days computed.
    """
    frames: list[pd.DataFrame] = []

    # --- HTML phase (FY2015+) ---
    if not pdf_only:
        html_start = max(start_fy, 2015)
        logger.info("=== HTML scraper: FY%d – FY%s ===", html_start, end_fy or "current")
        html_df = scrape_all_bulletins(start_fy=html_start, end_fy=end_fy)
        if not html_df.empty:
            logger.info("HTML scraper produced %d rows", len(html_df))
            frames.append(html_df)
        else:
            logger.warning("HTML scraper returned no data")

    # --- PDF phase (pre-FY2015) ---
    if not html_only:
        from src.pipeline.parse_pdf_bulletin import RAW_BULLETINS_DIR
        pdf_path = pdf_dir or RAW_BULLETINS_DIR
        logger.info("=== PDF parser: %s ===", pdf_path)
        pdf_df = parse_all_pdfs(pdf_path)
        if not pdf_df.empty:
            # Filter to requested FY range
            if end_fy:
                pdf_df = pdf_df[pdf_df["fiscal_year"] <= end_fy]
            pdf_df = pdf_df[pdf_df["fiscal_year"] >= start_fy]
            logger.info("PDF parser produced %d rows", len(pdf_df))
            frames.append(pdf_df)
        else:
            logger.info("No PDF data (PDFs may not be downloaded yet)")

    if not frames:
        logger.error("No data collected from any source.")
        return pd.DataFrame()

    df = pd.concat(frames, ignore_index=True)
    logger.info("Combined: %d rows before deduplication", len(df))

    # Deduplicate: for overlapping periods, HTML data takes precedence.
    # Since HTML frames were appended first, keep='first' keeps them.
    dup_key = _KEY_COLS + ["bulletin_year", "bulletin_month"]
    df = df.drop_duplicates(subset=dup_key, keep="first")
    logger.info("After deduplication: %d rows", len(df))

    # Compute month-over-month delta
    logger.info("Computing delta_days...")
    df = compute_delta_days(df)

    # Reorder and return
    present_cols = [c for c in _OUTPUT_COLS if c in df.columns]
    df = df[present_cols]

    return df


# ---------------------------------------------------------------------------
# Incremental update: append only new bulletins to an existing CSV
# ---------------------------------------------------------------------------

def incremental_update(
    existing_path: Path = OUTPUT_PATH,
    end_fy: Optional[int] = None,
) -> pd.DataFrame:
    """
    Append newly published bulletins to an existing bulletin_timeseries.csv.

    Reads the CSV to find the most recent (bulletin_year, bulletin_month),
    then scrapes only bulletins published after that point.

    Returns:
        Updated DataFrame (same as writing to disk).
    """
    if not existing_path.exists():
        logger.info("No existing file found; running full build.")
        return build_dataset(end_fy=end_fy, html_only=True)

    existing = pd.read_csv(existing_path, parse_dates=False)
    last_year = int(existing["bulletin_year"].max())
    last_month = int(
        existing.loc[existing["bulletin_year"] == last_year, "bulletin_month"].max()
    )
    logger.info("Existing data ends at %d/%02d; fetching newer bulletins...", last_year, last_month)

    from src.utils.date_utils import calendar_to_fiscal
    last_fy, _ = calendar_to_fiscal(last_year, last_month)

    new_df = scrape_all_bulletins(start_fy=last_fy, end_fy=end_fy)
    if new_df.empty:
        logger.info("No new bulletins found.")
        return existing

    combined = pd.concat([existing, new_df], ignore_index=True)
    dup_key = _KEY_COLS + ["bulletin_year", "bulletin_month"]
    combined = combined.drop_duplicates(subset=dup_key, keep="last")  # new data wins
    combined = compute_delta_days(combined)

    present_cols = [c for c in _OUTPUT_COLS if c in combined.columns]
    return combined[present_cols]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Build or update bulletin_timeseries.csv"
    )
    ap.add_argument(
        "--start-fy", type=int, default=1992,
        help="First fiscal year to include (default: 1992)"
    )
    ap.add_argument(
        "--end-fy", type=int, default=None,
        help="Last fiscal year to include (default: current FY)"
    )
    ap.add_argument(
        "--html-only", action="store_true",
        help="Run only the HTML scraper (skip PDF parser)"
    )
    ap.add_argument(
        "--pdf-only", action="store_true",
        help="Run only the PDF parser (skip HTML scraper)"
    )
    ap.add_argument(
        "--incremental", action="store_true",
        help="Append only new bulletins to an existing CSV"
    )
    ap.add_argument(
        "--output", default=str(OUTPUT_PATH),
        help="Output CSV path"
    )
    args = ap.parse_args()

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    output_path = Path(args.output)

    if args.incremental:
        df = incremental_update(existing_path=output_path, end_fy=args.end_fy)
    else:
        df = build_dataset(
            start_fy=args.start_fy,
            end_fy=args.end_fy,
            html_only=args.html_only,
            pdf_only=args.pdf_only,
        )

    if df.empty:
        logger.error("No data to write. Exiting.")
        return

    df.to_csv(output_path, index=False)
    logger.info("Wrote %d rows to %s", len(df), output_path)

    # Print a quick summary
    print(f"\nDataset summary ({len(df):,} rows):")
    print(f"  Bulletin range: {df['bulletin_year'].min()}/{df['bulletin_month'].min():02d}"
          f" – {df['bulletin_year'].max()}/{df['bulletin_month'].max():02d}")
    print(f"  Categories: {sorted(df['category'].unique())}")
    print(f"  Countries:  {sorted(df['chargeability'].unique())}")
    print(f"  Table types: {sorted(df['table_type'].unique())}")


if __name__ == "__main__":
    main()
