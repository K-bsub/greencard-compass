"""
Fetch USCIS quarterly I-485 pending inventory reports.

USCIS publishes "Immigration and Citizenship Data" Excel workbooks quarterly at:
  https://www.uscis.gov/tools/reports-and-studies/immigration-and-citizenship-data

Each workbook contains a tab with I-485 applications pending adjustment-of-status,
broken down by preference category and country of chargeability.

Usage:
    python -m src.pipeline.fetch_uscis_inventory
    python -m src.pipeline.fetch_uscis_inventory --list
    python -m src.pipeline.fetch_uscis_inventory --output data/processed/uscis_inventory.csv
"""

from __future__ import annotations

import argparse
import logging
import re
import time
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USCIS_DATA_URL = (
    "https://www.uscis.gov/tools/reports-and-studies/immigration-and-citizenship-data"
)
USER_AGENT = "visa-data-research/1.0"
REQUEST_DELAY = 2.0          # seconds between HTTP requests (polite scraper)
REQUEST_TIMEOUT = 30         # seconds

RAW_DIR = Path("data/raw/uscis_i485_inventory")
OUTPUT_PATH = Path("data/processed/uscis_inventory.csv")

# Detect I-485 inventory Excel links on the USCIS page
_I485_LINK_RE = re.compile(r"i-?485|adjustment.of.status|pending.inventory", re.I)
_EXCEL_EXT_RE = re.compile(r"\.(xlsx|xls)$", re.I)

# Fiscal-quarter parsing: "FY2023Q2", "fy23q3", "2023_q2" etc.
_FQ_RE = re.compile(r"(?:FY|fy)?(\d{2,4})[-_\s]?[Qq](\d)", re.I)

# Category label → our canonical codes (ordered: more specific first)
_CATEGORY_MAP: list[tuple[re.Pattern, str]] = [
    (re.compile(r"EB-?1|1st\s+pref.*employ|first\s+pref.*employ", re.I), "EB1"),
    (re.compile(r"EB-?2|2nd\s+pref.*employ|second\s+pref.*employ", re.I), "EB2"),
    (re.compile(r"EB-?3.*skilled|skilled.*worker|professional", re.I), "EB3S"),
    (re.compile(r"EB-?3.*other|other.*worker|unskilled", re.I), "EB3O"),
    (re.compile(r"EB-?4|4th\s+pref.*employ|fourth\s+pref.*employ|special.*imm", re.I), "EB4"),
    (re.compile(r"EB-?5.*regional|regional.*center", re.I), "EB5R"),
    (re.compile(r"EB-?5|5th\s+pref.*employ|fifth\s+pref.*employ|investor", re.I), "EB5U"),
    (re.compile(r"F-?1|1st\s+pref.*fam|first\s+pref.*fam|unmarried.*son.*citizen", re.I), "F1"),
    (re.compile(r"F-?2A|spouse.*lpr|child.*lpr|\b2a\b", re.I), "F2A"),
    (re.compile(r"F-?2B|unmarried.*son.*lpr|\b2b\b", re.I), "F2B"),
    (re.compile(r"F-?3|3rd\s+pref.*fam|third\s+pref.*fam|married.*son.*citizen", re.I), "F3"),
    (re.compile(r"F-?4|4th\s+pref.*fam|fourth\s+pref.*fam|sibling|brother|sister", re.I), "F4"),
]

# Country label → our canonical codes
_COUNTRY_MAP: list[tuple[re.Pattern, str]] = [
    (re.compile(r"china|prc|mainland", re.I), "CHN"),
    (re.compile(r"india", re.I), "IND"),
    (re.compile(r"mexico", re.I), "MEX"),
    (re.compile(r"philippine|pilipino|filipin", re.I), "PHL"),
    (re.compile(r"all\s+other|rest.of.world|row|other\s+countries|worldwide|all\s+countries", re.I), "ROW"),
]

_OUTPUT_COLS = [
    "fiscal_year",
    "fiscal_quarter",
    "category",
    "chargeability",
    "pending_count",
]


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _get(url: str, session: requests.Session) -> requests.Response:
    """GET with polite delay and timeout."""
    time.sleep(REQUEST_DELAY)
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp


# ---------------------------------------------------------------------------
# USCIS page scraping: find Excel download links
# ---------------------------------------------------------------------------

def get_inventory_links(session: requests.Session) -> list[dict]:
    """
    Scrape the USCIS data page and return a list of dicts describing each
    I-485 inventory Excel file::

        {"url": str, "filename": str, "fiscal_year": int|None, "fiscal_quarter": int|None}
    """
    logger.info("Fetching USCIS data index: %s", USCIS_DATA_URL)
    resp = _get(USCIS_DATA_URL, session)
    soup = BeautifulSoup(resp.text, "lxml")

    links: list[dict] = []
    seen_urls: set[str] = set()

    for a in soup.find_all("a", href=True):
        href: str = a["href"]
        text: str = a.get_text(" ", strip=True)

        # Must be an Excel file AND mention I-485 / inventory
        if not _EXCEL_EXT_RE.search(href) and not _EXCEL_EXT_RE.search(text):
            continue
        if not _I485_LINK_RE.search(href) and not _I485_LINK_RE.search(text):
            continue

        # Normalize URL
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/"):
            href = "https://www.uscis.gov" + href

        if href in seen_urls:
            continue
        seen_urls.add(href)

        filename = href.split("/")[-1].split("?")[0]
        fy, fq = _parse_fq_from_string(href + " " + text)

        links.append({"url": href, "filename": filename, "fiscal_year": fy, "fiscal_quarter": fq})
        logger.debug("Found link: %s (FY%s Q%s)", filename, fy, fq)

    logger.info("Found %d I-485 inventory links", len(links))
    return links


def _parse_fq_from_string(s: str) -> tuple[Optional[int], Optional[int]]:
    """Extract (fiscal_year, fiscal_quarter) from a string like 'FY2023Q2'."""
    m = _FQ_RE.search(s)
    if not m:
        return None, None
    year_raw, quarter = int(m.group(1)), int(m.group(2))
    if year_raw < 100:
        year_raw += 2000 if year_raw <= 30 else 1900
    return year_raw, quarter


# ---------------------------------------------------------------------------
# Excel parsing
# ---------------------------------------------------------------------------

def parse_inventory_excel(
    path: Path,
    fiscal_year: Optional[int],
    fiscal_quarter: Optional[int],
) -> pd.DataFrame:
    """
    Parse a USCIS I-485 pending inventory Excel workbook.

    Returns a tidy DataFrame with columns:
        fiscal_year, fiscal_quarter, category, chargeability, pending_count
    """
    logger.info("Parsing %s (FY%s Q%s)", path.name, fiscal_year, fiscal_quarter)

    xl = pd.ExcelFile(path, engine="openpyxl")
    sheet_name = _pick_sheet(xl.sheet_names)
    df_raw = xl.parse(sheet_name, header=None)

    records = _extract_records(df_raw, fiscal_year, fiscal_quarter)
    if not records:
        logger.warning("No records extracted from %s (sheet: %s)", path.name, sheet_name)
        return pd.DataFrame(columns=_OUTPUT_COLS)

    return pd.DataFrame(records, columns=_OUTPUT_COLS)


def _pick_sheet(sheet_names: list[str]) -> str:
    """Pick the most relevant sheet from an I-485 workbook."""
    for name in sheet_names:
        if re.search(r"pending|i-?485|inventory|adjus", name, re.I):
            return name
    return sheet_names[0]


def _extract_records(
    df_raw: pd.DataFrame,
    fiscal_year: Optional[int],
    fiscal_quarter: Optional[int],
) -> list[dict]:
    """
    Walk a raw Excel sheet to find category × country count tables.
    Returns list of record dicts.
    """
    records: list[dict] = []
    raw_str = df_raw.fillna("").astype(str)

    # Locate header row: first row containing 2+ country tokens
    header_row_idx: Optional[int] = None
    country_cols: dict[int, str] = {}
    category_col: int = 0

    for row_idx in range(min(25, len(raw_str))):
        row = raw_str.iloc[row_idx]
        tentative: dict[int, str] = {}
        cat_col_candidate: Optional[int] = None

        for col_idx, cell in enumerate(row):
            country = _map_country(cell)
            if country:
                tentative[col_idx] = country
            if re.search(r"category|preference|type|class|visa\s+class", cell, re.I):
                cat_col_candidate = col_idx

        if len(tentative) >= 2:
            header_row_idx = row_idx
            country_cols = tentative
            category_col = cat_col_candidate if cat_col_candidate is not None else 0
            logger.debug("  Header row %d: %s", row_idx, dict(list(tentative.items())[:5]))
            break

    if header_row_idx is None:
        logger.debug("  Could not detect header row; skipping sheet.")
        return records

    # Scan data rows below header
    for row_idx in range(header_row_idx + 1, len(raw_str)):
        row = raw_str.iloc[row_idx]
        cat_label = str(row.iloc[category_col]).strip()
        category = _map_category(cat_label)
        if not category:
            continue

        for col_idx, chargeability in country_cols.items():
            try:
                val_raw = str(row.iloc[col_idx])
                val_clean = re.sub(r"[,\s*†‡]", "", val_raw)
                if not val_clean or val_clean.lower() in ("nan", "none", "-", ""):
                    continue
                count = int(float(val_clean))
            except (ValueError, TypeError):
                continue

            records.append(
                {
                    "fiscal_year": fiscal_year,
                    "fiscal_quarter": fiscal_quarter,
                    "category": category,
                    "chargeability": chargeability,
                    "pending_count": count,
                }
            )

    logger.debug("  Extracted %d records", len(records))
    return records


def _map_category(label: str) -> Optional[str]:
    for pattern, code in _CATEGORY_MAP:
        if pattern.search(label):
            return code
    return None


def _map_country(label: str) -> Optional[str]:
    for pattern, code in _COUNTRY_MAP:
        if pattern.search(label):
            return code
    return None


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def fetch_inventory(
    raw_dir: Path = RAW_DIR,
    output_path: Path = OUTPUT_PATH,
    force_redownload: bool = False,
) -> pd.DataFrame:
    """
    Discover, download, and parse all USCIS I-485 inventory Excel files.
    Returns merged tidy DataFrame; also saves to *output_path*.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    # Discover links on USCIS page
    links = get_inventory_links(session)
    if not links:
        logger.warning("No inventory links found on USCIS page; using cached files only.")

    # Download missing files
    downloaded: list[dict] = []
    for link in links:
        dest = raw_dir / link["filename"]
        if dest.exists() and not force_redownload:
            logger.info("Skipping (cached): %s", dest.name)
        else:
            logger.info("Downloading: %s", link["url"])
            try:
                resp = _get(link["url"], session)
                dest.write_bytes(resp.content)
                logger.info("  Saved %d bytes → %s", len(resp.content), dest.name)
            except Exception as exc:
                logger.warning("  Download failed for %s: %s", link["url"], exc)
                continue
        downloaded.append({**link, "path": dest})

    # Also include any manually placed files in raw_dir
    downloaded_paths = {d["path"] for d in downloaded if "path" in d}
    for xlsx_path in sorted(raw_dir.glob("*.xls*")):
        if xlsx_path not in downloaded_paths:
            fy, fq = _parse_fq_from_string(xlsx_path.name)
            downloaded.append({"path": xlsx_path, "fiscal_year": fy, "fiscal_quarter": fq})

    if not downloaded:
        logger.error(
            "No files to parse. Place .xlsx files in %s or check network connectivity.", raw_dir
        )
        return pd.DataFrame(columns=_OUTPUT_COLS)

    # Parse each file
    frames: list[pd.DataFrame] = []
    for entry in downloaded:
        try:
            df = parse_inventory_excel(entry["path"], entry["fiscal_year"], entry["fiscal_quarter"])
            if not df.empty:
                frames.append(df)
        except Exception as exc:
            logger.warning("Parse failed for %s: %s", entry["path"].name, exc)

    if not frames:
        logger.error("No data extracted from any inventory file.")
        return pd.DataFrame(columns=_OUTPUT_COLS)

    merged = (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates(subset=["fiscal_year", "fiscal_quarter", "category", "chargeability"])
        .sort_values(["fiscal_year", "fiscal_quarter", "category", "chargeability"])
        .reset_index(drop=True)
    )

    merged.to_csv(output_path, index=False)
    n_quarters = merged[["fiscal_year", "fiscal_quarter"]].drop_duplicates().shape[0]
    logger.info(
        "Saved %d rows (%d FY/quarter snapshots) → %s", len(merged), n_quarters, output_path
    )
    return merged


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
        description="Fetch and parse USCIS quarterly I-485 pending inventory data."
    )
    ap.add_argument(
        "--raw-dir", default=str(RAW_DIR),
        help=f"Directory for raw Excel downloads (default: {RAW_DIR})",
    )
    ap.add_argument(
        "--output", default=str(OUTPUT_PATH),
        help=f"Output CSV path (default: {OUTPUT_PATH})",
    )
    ap.add_argument(
        "--force", action="store_true",
        help="Re-download files even if already cached locally.",
    )
    ap.add_argument(
        "--list", action="store_true", dest="list_only",
        help="List discovered download links without downloading.",
    )
    args = ap.parse_args()

    if args.list_only:
        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        links = get_inventory_links(session)
        for lnk in links:
            print(f"  FY{lnk['fiscal_year']} Q{lnk['fiscal_quarter']}: {lnk['url']}")
        print(f"\nTotal: {len(links)} links found")
    else:
        result = fetch_inventory(
            raw_dir=Path(args.raw_dir),
            output_path=Path(args.output),
            force_redownload=args.force,
        )
        if not result.empty:
            print(f"\n{len(result)} rows | {result['fiscal_year'].nunique()} fiscal years")
            print(result.head(10).to_string(index=False))
