"""
DOS Visa Bulletin HTML Scraper (FY2015 - present)

Fetches bulletin pages from travel.state.gov and parses the employment-based
and family-based priority date tables into structured rows matching the schema
in docs/naming-conventions.md.

Usage (standalone):
    python -m src.pipeline.scrape_bulletin
"""

import logging
import re
import time
from datetime import date
from typing import Optional

import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.utils.date_utils import calendar_to_fiscal, parse_bulletin_date

logger = logging.getLogger(__name__)

BASE_URL = "https://travel.state.gov"
BULLETIN_INDEX_URL = (
    "https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html"
)

# Seconds to wait between requests; be a polite scraper
REQUEST_DELAY = 2.0

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; GreenCardCompass/0.1; "
        "research/data-collection; open-source project)"
    )
}

MONTH_NAMES: dict[str, int] = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}

# Country column keyword → chargeability code
_COUNTRY_KEYWORDS: list[tuple[str, str]] = [
    ("CHARGEABILITY", "ROW"),
    ("ALL", "ROW"),
    ("CHINA", "CHN"),
    ("INDIA", "IND"),
    ("MEXICO", "MEX"),
    ("PHIL", "PHL"),
]

# Employment-based row label patterns → category code
# Ordered so more-specific patterns come before broad fallbacks
EB_ROW_MAP: list[tuple[re.Pattern, str]] = [
    (re.compile(r"skilled\s+workers.*prof|3rd.*skilled\s+workers", re.I), "EB3S"),
    (re.compile(r"other\s+workers|unskilled", re.I), "EB3O"),
    (re.compile(r"rural", re.I), "EB5R"),
    (re.compile(r"high.{0,10}unemp", re.I), "EB5HU"),
    (re.compile(r"infrastructure", re.I), "EB5I"),
    (re.compile(r"unreserved|C5.*T5|T5.*C5|5th\s+unreserved", re.I), "EB5U"),
    (re.compile(r"\b1st\b", re.I), "EB1"),
    (re.compile(r"\b2nd\b", re.I), "EB2"),
    (re.compile(r"\b3rd\b", re.I), "EB3S"),  # fallback when not split
    (re.compile(r"\b4th\b", re.I), "EB4"),
    (re.compile(r"\b5th\b", re.I), "EB5U"),  # generic 5th fallback
]

# Family-based row label patterns → category code
FB_ROW_MAP: list[tuple[re.Pattern, str]] = [
    (re.compile(r"2[-\s]?A|F2A", re.I), "F2A"),
    (re.compile(r"2[-\s]?B|F2B", re.I), "F2B"),
    (re.compile(r"\b1st\b|^F[-\s]?1", re.I), "F1"),
    (re.compile(r"\b3rd\b|^F[-\s]?3", re.I), "F3"),
    (re.compile(r"\b4th\b|^F[-\s]?4", re.I), "F4"),
]


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _fetch(url: str, session: requests.Session) -> Optional[BeautifulSoup]:
    """Fetch a URL and return a BeautifulSoup tree, or None on error."""
    try:
        resp = session.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "lxml")
    except requests.RequestException as exc:
        logger.error("HTTP error fetching %s: %s", url, exc)
        return None


# ---------------------------------------------------------------------------
# Index page parsing
# ---------------------------------------------------------------------------

def get_bulletin_urls(session: Optional[requests.Session] = None) -> list[dict]:
    """
    Fetch the bulletin index page and return a list of individual bulletin entries.

    Each entry is a dict with keys:
        url        – full URL of the bulletin page
        link_year  – calendar year in the URL (year the bulletin is *for*)
        month_name – month name string (e.g., 'march')
    """
    session = session or requests.Session()
    soup = _fetch(BULLETIN_INDEX_URL, session)
    if soup is None:
        return []

    # Match: /visa-bulletin/{folder_year}/visa-bulletin-for-{month}-{year}.html
    pattern = re.compile(
        r"/visa-bulletin/\d{4}/visa-bulletin-for-(\w+)-(\d{4})\.html",
        re.I,
    )

    seen: set[str] = set()
    results: list[dict] = []

    for a in soup.find_all("a", href=True):
        href: str = a["href"]
        m = pattern.search(href)
        if not m:
            continue
        month_name, year_str = m.group(1).lower(), m.group(2)
        if month_name not in MONTH_NAMES:
            continue
        full_url = (BASE_URL + href) if href.startswith("/") else href
        if full_url in seen:
            continue
        seen.add(full_url)
        results.append({
            "url": full_url,
            "link_year": int(year_str),
            "month_name": month_name,
        })

    logger.info("Found %d bulletin links on index page", len(results))
    return results


# ---------------------------------------------------------------------------
# Column / row label mapping helpers
# ---------------------------------------------------------------------------

def _map_column_headers(header_cells: list[str]) -> list[Optional[str]]:
    """
    Convert a list of raw header cell strings to chargeability codes.
    Returns None for unrecognised columns (including the label column).
    """
    result: list[Optional[str]] = []
    for text in header_cells:
        upper = text.upper().strip()
        code: Optional[str] = None
        for keyword, chargeability in _COUNTRY_KEYWORDS:
            if keyword in upper:
                code = chargeability
                break
        result.append(code)
    return result


def _map_row_label(label: str, is_eb: bool) -> Optional[str]:
    """Return category code for a row label, or None if not recognised."""
    row_map = EB_ROW_MAP if is_eb else FB_ROW_MAP
    for pattern, code in row_map:
        if pattern.search(label.strip()):
            return code
    return None


# ---------------------------------------------------------------------------
# Single-table parser
# ---------------------------------------------------------------------------

def _parse_html_table(
    table_el,
    table_type: str,
    bulletin_year: int,
    bulletin_month: int,
    is_eb: bool,
) -> list[dict]:
    """
    Parse one <table> element into a list of row dicts.

    Handles the common DOS format where the first column is a category label
    and subsequent columns are one per chargeability country.
    """
    rows = table_el.find_all("tr")
    col_codes: Optional[list[Optional[str]]] = None
    data_rows: list[list[str]] = []

    for row in rows:
        cells = row.find_all(["th", "td"])
        texts = [c.get_text(" ", strip=True) for c in cells]

        if col_codes is None:
            # Detect header row by country keywords
            joined = " ".join(texts).upper()
            if any(kw in joined for kw in ("INDIA", "CHINA", "MEXICO", "PHIL", "CHARGEABILITY")):
                col_codes = _map_column_headers(texts)
                continue
        else:
            data_rows.append(texts)

    if col_codes is None or not data_rows:
        return []

    fiscal_year, fiscal_month = calendar_to_fiscal(bulletin_year, bulletin_month)
    records: list[dict] = []

    for texts in data_rows:
        if not texts or not texts[0].strip():
            continue
        label = texts[0].strip()
        if len(label) < 2:
            continue

        category = _map_row_label(label, is_eb)
        if category is None:
            continue

        for col_idx, country_code in enumerate(col_codes):
            # Skip first column (it's the label) and unrecognised columns
            if country_code is None or col_idx == 0:
                continue
            if col_idx >= len(texts):
                continue

            raw_val = texts[col_idx].strip()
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
# Single-bulletin-page scraper
# ---------------------------------------------------------------------------

def _classify_table(table_el, bulletin_year: int) -> tuple[str, bool]:
    """
    Determine (table_type, is_eb) for a given <table> element.

    Strategy: examine heading text immediately before the table.
    Falls back to scanning the table's own header row.
    """
    # Gather context text from nearby headings / paragraphs
    context = ""
    for tag in ("h2", "h3", "h4", "p", "b", "strong", "caption"):
        prev = table_el.find_previous(tag)
        if prev:
            context = prev.get_text(" ", strip=True).upper()
            break

    # Check table's own first row for EB/FB keywords
    first_row = table_el.find("tr")
    row_text = first_row.get_text(" ", strip=True).upper() if first_row else ""
    combined = context + " " + row_text

    is_eb = "EMPLOYMENT" in combined
    is_fb = "FAMILY" in combined

    if not is_eb and not is_fb:
        return "", False  # Can't classify → skip

    table_type = "FAD"
    if "FINAL ACTION" in combined or "TABLE A" in combined:
        table_type = "FAD"
    elif "FILING" in combined or "TABLE B" in combined:
        table_type = "DFF"
    # Bulletins before ~FY2015 only have FAD; leave default as FAD

    return table_type, is_eb


def scrape_bulletin_page(
    url: str,
    bulletin_year: int,
    bulletin_month: int,
    session: Optional[requests.Session] = None,
) -> list[dict]:
    """
    Fetch and parse a single bulletin page.

    Args:
        url: Full URL of the bulletin HTML page.
        bulletin_year:  Calendar year the bulletin covers.
        bulletin_month: Calendar month the bulletin is for (1-12).
        session: Optional requests.Session to reuse.

    Returns:
        List of row dicts (may be empty if parsing fails).
    """
    session = session or requests.Session()
    soup = _fetch(url, session)
    if soup is None:
        return []

    records: list[dict] = []

    for table_el in soup.find_all("table"):
        table_type, is_eb = _classify_table(table_el, bulletin_year)
        if not table_type:
            continue

        rows = _parse_html_table(
            table_el, table_type, bulletin_year, bulletin_month, is_eb
        )
        records.extend(rows)

    return records


# ---------------------------------------------------------------------------
# Full scrape (all bulletins in a fiscal year range)
# ---------------------------------------------------------------------------

def scrape_all_bulletins(
    start_fy: int = 2015,
    end_fy: Optional[int] = None,
    session: Optional[requests.Session] = None,
) -> pd.DataFrame:
    """
    Scrape all HTML bulletins from start_fy through end_fy inclusive.

    Args:
        start_fy: First fiscal year to include (minimum: 2015).
        end_fy:   Last fiscal year to include (default: current FY).
        session:  Optional shared requests.Session.

    Returns:
        DataFrame conforming to the bulletin_timeseries schema.
    """
    if end_fy is None:
        today = date.today()
        end_fy, _ = calendar_to_fiscal(today.year, today.month)

    session = session or requests.Session()
    logger.info("Fetching bulletin index page...")
    entries = get_bulletin_urls(session)
    if not entries:
        logger.warning("No bulletin URLs found. Check network or index page structure.")
        return pd.DataFrame()

    all_records: list[dict] = []

    for entry in entries:
        month = MONTH_NAMES.get(entry["month_name"], 0)
        if month == 0:
            continue
        year = entry["link_year"]
        fy, _ = calendar_to_fiscal(year, month)

        if fy < start_fy or fy > end_fy:
            continue

        logger.info("  Scraping FY%d bulletin %d/%02d ...", fy, year, month)
        rows = scrape_bulletin_page(entry["url"], year, month, session)

        if rows:
            logger.info("    → %d rows", len(rows))
            all_records.extend(rows)
        else:
            logger.warning("    → No rows parsed from %s", entry["url"])

        time.sleep(REQUEST_DELAY)

    if not all_records:
        return pd.DataFrame()

    df = pd.DataFrame(all_records)
    # Ensure priority_date is stored as Python date objects (not Timestamps)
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

    ap = argparse.ArgumentParser(description="Scrape DOS Visa Bulletin HTML pages")
    ap.add_argument("--start-fy", type=int, default=2015)
    ap.add_argument("--end-fy", type=int, default=None)
    ap.add_argument("--output", default="data/processed/bulletin_html.csv")
    args = ap.parse_args()

    df = scrape_all_bulletins(start_fy=args.start_fy, end_fy=args.end_fy)
    if df.empty:
        print("No data scraped.")
    else:
        from pathlib import Path
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(args.output, index=False)
        print(f"Wrote {len(df)} rows to {args.output}")
