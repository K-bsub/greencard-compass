"""
Read the four tables of a saved Visa Bulletin web page (October 2015 onward).

The page must be a file that a person saved: travel.state.gov does not serve bulletins to scripts.
Anything unexpected raises an error instead of being skipped.
"""

import re
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from src.pipeline.codes import category_of, country_of
from src.utils.date_utils import parse_bulletin_date

# Each table's title is in the text before it, such as "A. FINAL ACTION DATES FOR
# FAMILY-SPONSORED PREFERENCE CASES". The notes around it can name either table too.
_TITLE = re.compile(r"\b(FINAL ACTION DATES|DATES FOR FILING)\s+(?:(?:FOR|OF)\s+)?(?:FAMILY|EMPLOYMENT)", re.I)


_PAGE_TITLE = re.compile(r"Visa Bulletin for ([A-Z]+ \d{4})", re.I)


def _text(element) -> str:
    return " ".join(element.get_text(" ", strip=True).split())


def _table_type(table) -> str:
    """The last full title between the previous table and this one."""
    before = []
    for node in table.find_all_previous(string=True):
        if node.find_parent("table"):
            break
        before.append(str(node))
    titles = _TITLE.findall(" ".join(" ".join(reversed(before)).split()))
    if not titles:
        raise ValueError("A table of the bulletin has no title")
    return "FAD" if titles[-1].upper().startswith("FINAL") else "DFF"


def read_page(path: Path) -> list[dict]:
    """The cells of a saved page. The month comes from the page's title, not the file's name."""
    html = path.read_bytes()
    title = BeautifulSoup(html, "lxml").title
    match = _PAGE_TITLE.fullmatch(_text(title)) if title else None
    if not match:
        raise ValueError("The page's title is not 'Visa Bulletin For (month) (year)'")
    month = datetime.strptime(match.group(1).title(), "%B %Y")
    return parse_page(html, month.year, month.month)


def parse_page(html: str | bytes, year: int, month: int) -> list[dict]:
    """One dict per cell of the four tables."""
    records = []
    found = []
    for table in BeautifulSoup(html, "lxml").find_all("table"):
        rows = [[_text(cell) for cell in row.find_all(["td", "th"])] for row in table.find_all("tr")]
        rows = [row for row in rows if any(row)]
        if not rows or not any("INDIA" in cell.upper() for cell in rows[0]):
            continue
        table_type = _table_type(table)
        countries = [country_of(header) for header in rows[0][1:]]
        found.append((table_type, "family" if "family" in rows[0][0].lower() else "employment"))
        for label, *cells in rows[1:]:
            category = category_of(label)
            if len(cells) != len(countries):
                raise ValueError(f"Row {label!r} has {len(cells)} cells for {len(countries)} countries")
            for country, cell in zip(countries, cells):
                date, current, unavailable = parse_bulletin_date(cell)
                records.append({
                    "bulletin_year": year, "bulletin_month": month, "table_type": table_type,
                    "category": category, "chargeability": country,
                    "priority_date": date, "is_current": current, "is_unavailable": unavailable,
                })
    expected = [("DFF", "employment"), ("DFF", "family"), ("FAD", "employment"), ("FAD", "family")]
    if sorted(found) != expected:
        raise ValueError(f"Expected four tables in the bulletin, found {sorted(found)}")
    return records
