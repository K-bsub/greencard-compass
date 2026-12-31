"""
DOS Visa Bulletin PDF Parser (pre-FY2015)

Parses priority date tables from pre-downloaded visa bulletin PDFs.
Pre-2015 bulletins were distributed as plain-text-within-PDF documents with
varying table layouts. This module uses pdfplumber for table extraction and
falls back to regex-based line scanning when table detection fails.

Pre-requisite: PDFs must be downloaded to data/raw/bulletins/ with filenames
following the convention:
    bulletin_{YYYY}_{MM}.pdf   (e.g., bulletin_2014_01.pdf)

Usage (standalone):
    python -m src.pipeline.parse_pdf_bulletin [--bulletins-dir data/raw/bulletins]
"""

import logging
import re
from pathlib import Path
from typing import Optional

import pandas as pd
import pdfplumber

from src.utils.date_utils import calendar_to_fiscal, parse_bulletin_date

logger = logging.getLogger(__name__)

RAW_BULLETINS_DIR = Path("data/raw/bulletins")

# Standard country column order for fallback (when headers can't be detected)
_COUNTRY_ORDER = ["ROW", "CHN", "IND", "MEX", "PHL"]

# Employment-based row label patterns (specific before general)
EB_ROW_MAP: list[tuple[re.Pattern, str]] = [
    (re.compile(r"skilled\s+workers.*prof|3rd.*skilled", re.I), "EB3S"),
    (re.compile(r"other\s+workers|unskilled", re.I), "EB3O"),
    (re.compile(r"rural", re.I), "EB5R"),
    (re.compile(r"high.{0,10}unemp", re.I), "EB5HU"),
    (re.compile(r"infrastructure", re.I), "EB5I"),
    (re.compile(r"unreserved|C5.*T5|T5.*C5|5th\s+unreserved", re.I), "EB5U"),
    (re.compile(r"\b1st\b|\bfirst\b", re.I), "EB1"),
    (re.compile(r"\b2nd\b|\bsecond\b", re.I), "EB2"),
    (re.compile(r"\b3rd\b|\bthird\b", re.I), "EB3S"),
    (re.compile(r"\b4th\b|\bfourth\b", re.I), "EB4"),
    (re.compile(r"\b5th\b|\bfifth\b", re.I), "EB5U"),
]

# Family-based row label patterns
FB_ROW_MAP: list[tuple[re.Pattern, str]] = [
    (re.compile(r"2[-\s]?A|F2A", re.I), "F2A"),
    (re.compile(r"2[-\s]?B|F2B", re.I), "F2B"),
    (re.compile(r"\b1st\b|^F[-\s]?1|\bfirst\b", re.I), "F1"),
    (re.compile(r"\b3rd\b|^F[-\s]?3|\bthird\b", re.I), "F3"),
    (re.compile(r"\b4th\b|^F[-\s]?4|\bfourth\b", re.I), "F4"),
]

# Regex matching a single bulletin date cell value
_DATE_TOKEN_RE = re.compile(
    r"\b(\d{1,2}[-\s]?[A-Z]{3}[-\s]?\d{2,4}|Current|Unavailable|[CU])\b",
    re.I,
)


# ---------------------------------------------------------------------------
# Row/column label helpers (shared with HTML scraper logic)
# ---------------------------------------------------------------------------

def _map_row_label(label: str, is_eb: bool) -> Optional[str]:
    """Map a row label string to a category code, or None if unrecognised."""
    row_map = EB_ROW_MAP if is_eb else FB_ROW_MAP
    for pattern, code in row_map:
        if pattern.search(label.strip()):
            return code
    return None


def _map_column_headers(header_cells: list[str]) -> list[Optional[str]]:
    """Convert header cell strings to chargeability codes."""
    keywords = [
        ("CHARGEABILITY", "ROW"),
        ("ALL", "ROW"),
        ("CHINA", "CHN"),
        ("INDIA", "IND"),
        ("MEXICO", "MEX"),
        ("PHIL", "PHL"),
    ]
    result: list[Optional[str]] = []
    for text in header_cells:
        upper = (text or "").upper().strip()
        code: Optional[str] = None
        for kw, ch in keywords:
            if kw in upper:
                code = ch
                break
        result.append(code)
    return result


# ---------------------------------------------------------------------------
# Page classification helpers
# ---------------------------------------------------------------------------

def _detect_table_type(text: str) -> str:
    upper = text.upper()
    if "FINAL ACTION" in upper:
        return "FAD"
    if "FILING" in upper or "DATE FOR FILING" in upper:
        return "DFF"
    return "FAD"  # Pre-2015 bulletins only have FAD


def _detect_is_eb(text: str) -> Optional[bool]:
    upper = text.upper()
    if "EMPLOYMENT" in upper:
        return True
    if "FAMILY" in upper:
        return False
    return None


# ---------------------------------------------------------------------------
# Raw-table parser (list-of-lists → row dicts)
# ---------------------------------------------------------------------------

def _parse_raw_table(
    raw_table: list[list],
    table_type: str,
    bulletin_year: int,
    bulletin_month: int,
    is_eb: bool,
) -> list[dict]:
    """Convert a pdfplumber extracted table into bulletin row dicts."""
    if not raw_table:
        return []

    # Find header row: first row that contains country-name keywords
    header_idx: Optional[int] = None
    for i, row in enumerate(raw_table):
        joined = " ".join(str(c or "") for c in row).upper()
        if any(kw in joined for kw in ("INDIA", "CHINA", "MEXICO", "PHIL", "CHARGEABILITY")):
            header_idx = i
            break

    if header_idx is None:
        # Fallback: assume 6-column layout (label + 5 countries)
        if raw_table and len(raw_table[0]) >= 6:
            col_map: list[tuple[int, str]] = list(enumerate(_COUNTRY_ORDER, start=1))
            data_start = 0
        else:
            return []
    else:
        header_cells = [str(c or "") for c in raw_table[header_idx]]
        codes = _map_column_headers(header_cells)
        col_map = [
            (ci, code)
            for ci, code in enumerate(codes)
            if code is not None and ci > 0
        ]
        data_start = header_idx + 1

    fiscal_year, fiscal_month = calendar_to_fiscal(bulletin_year, bulletin_month)
    records: list[dict] = []

    for row in raw_table[data_start:]:
        if not row or not row[0]:
            continue
        label = str(row[0]).strip()
        if len(label) < 2:
            continue

        category = _map_row_label(label, is_eb)
        if category is None:
            continue

        for ci, country_code in col_map:
            if ci >= len(row):
                continue
            raw_val = str(row[ci] or "").strip()
            priority_date, is_current, is_unavailable = parse_bulletin_date(raw_val)

            records.append({
                "bulletin_year": bulletin_year,
                "bulletin_month": bulletin_month,
                "fiscal_year": fiscal_year,
                "fiscal_month": fiscal_month,
                "table_type": table_type,
                "category": category,
                "chargeability": country_code,
                "priority_date": None if (is_current or is_unavailable) else priority_date,
                "is_current": is_current,
                "is_unavailable": is_unavailable,
            })

    return records


# ---------------------------------------------------------------------------
# Text-based fallback parser
# ---------------------------------------------------------------------------

def _parse_text_fallback(
    page_text: str,
    table_type: str,
    bulletin_year: int,
    bulletin_month: int,
    is_eb: bool,
) -> list[dict]:
    """
    Last-resort text parser: scan lines for rows that contain multiple date/C/U tokens.

    Pre-2015 PDFs sometimes fail table extraction entirely. This parser tokenises
    each line and treats lines with ≥3 date tokens as data rows.
    """
    fiscal_year, fiscal_month = calendar_to_fiscal(bulletin_year, bulletin_month)
    records: list[dict] = []

    for line in page_text.split("\n"):
        tokens = _DATE_TOKEN_RE.findall(line)
        if len(tokens) < 3:
            continue  # Need at least 3 values (ROW, CHN, IND at minimum)

        # Label = everything that's not a date token
        label = _DATE_TOKEN_RE.sub("", line).strip()
        label = re.sub(r"\s+", " ", label).strip()
        if not label or len(label) < 2:
            continue

        category = _map_row_label(label, is_eb)
        if category is None:
            continue

        countries = _COUNTRY_ORDER[:len(tokens)]
        for country_code, raw_val in zip(countries, tokens):
            priority_date, is_current, is_unavailable = parse_bulletin_date(raw_val)
            records.append({
                "bulletin_year": bulletin_year,
                "bulletin_month": bulletin_month,
                "fiscal_year": fiscal_year,
                "fiscal_month": fiscal_month,
                "table_type": table_type,
                "category": category,
                "chargeability": country_code,
                "priority_date": None if (is_current or is_unavailable) else priority_date,
                "is_current": is_current,
                "is_unavailable": is_unavailable,
            })

    return records


# ---------------------------------------------------------------------------
# Single PDF parser
# ---------------------------------------------------------------------------

def parse_pdf_bulletin(
    pdf_path: Path,
    bulletin_year: int,
    bulletin_month: int,
) -> list[dict]:
    """
    Parse a single visa bulletin PDF into row dicts.

    Tries pdfplumber table extraction first; falls back to text scanning.

    Args:
        pdf_path:       Path to the PDF file.
        bulletin_year:  Calendar year the bulletin covers.
        bulletin_month: Calendar month (1-12).

    Returns:
        List of row dicts.
    """
    records: list[dict] = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""

                table_type = _detect_table_type(page_text)
                is_eb = _detect_is_eb(page_text)
                if is_eb is None:
                    continue

                # Prefer structured table extraction
                tables = page.extract_tables()
                if tables:
                    # Use the widest table (most columns) on the page
                    best = max(tables, key=lambda t: max((len(r) for r in t), default=0))
                    rows = _parse_raw_table(
                        best, table_type, bulletin_year, bulletin_month, is_eb
                    )
                    if rows:
                        records.extend(rows)
                        continue

                # Fallback: text-based scan
                text_rows = _parse_text_fallback(
                    page_text, table_type, bulletin_year, bulletin_month, is_eb
                )
                records.extend(text_rows)

    except Exception as exc:
        logger.error("Error parsing %s: %s", pdf_path, exc)

    return records


# ---------------------------------------------------------------------------
# Batch parser
# ---------------------------------------------------------------------------

_FILENAME_RE = re.compile(r"bulletin_(\d{4})_(\d{2})\.pdf", re.I)


def parse_all_pdfs(bulletins_dir: Path = RAW_BULLETINS_DIR) -> pd.DataFrame:
    """
    Parse all PDF bulletins found in bulletins_dir.

    Expects filenames: bulletin_{YYYY}_{MM}.pdf

    Returns:
        DataFrame conforming to bulletin_timeseries schema (may be empty
        if no PDFs are found or none parse successfully).
    """
    pdf_files = sorted(bulletins_dir.glob("bulletin_*.pdf"))
    if not pdf_files:
        logger.info("No PDF bulletins found in %s — skipping PDF phase.", bulletins_dir)
        return pd.DataFrame()

    all_records: list[dict] = []

    for pdf_path in pdf_files:
        m = _FILENAME_RE.match(pdf_path.name)
        if not m:
            logger.warning("Skipping %s (filename doesn't match bulletin_YYYY_MM.pdf)", pdf_path.name)
            continue

        year, month = int(m.group(1)), int(m.group(2))
        logger.info("Parsing %s ...", pdf_path.name)
        rows = parse_pdf_bulletin(pdf_path, year, month)

        if rows:
            logger.info("  → %d rows", len(rows))
            all_records.extend(rows)
        else:
            logger.warning("  → No rows parsed from %s", pdf_path.name)

    if not all_records:
        return pd.DataFrame()

    df = pd.DataFrame(all_records)
    df["priority_date"] = pd.to_datetime(df["priority_date"], errors="coerce").dt.date
    return df


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )

    ap = argparse.ArgumentParser(description="Parse pre-2015 DOS Visa Bulletin PDFs")
    ap.add_argument(
        "--bulletins-dir",
        default=str(RAW_BULLETINS_DIR),
        help="Directory containing bulletin_YYYY_MM.pdf files",
    )
    ap.add_argument("--output", default="data/processed/bulletin_pdf.csv")
    args = ap.parse_args()

    df = parse_all_pdfs(Path(args.bulletins_dir))
    if df.empty:
        print("No data parsed.")
    else:
        from pathlib import Path as _Path
        _Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(args.output, index=False)
        print(f"Wrote {len(df)} rows to {args.output}")
