"""
Utility functions for parsing and handling Visa Bulletin date values.

The Visa Bulletin uses three special values in addition to actual dates:
  - 'C' : Current -- no backlog; all applicants in this category/country may proceed
  - 'U' : Unavailable -- no visas available in this category for this country
  - An actual date string (e.g., '01JAN18', '01JAN2018', '01-JAN-18')
"""

from datetime import date
import re

_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
_DATE = re.compile(r"(\d{1,2})[ -]?([A-Z]{3})[ -]?(\d{4}|\d{2})")


def parse_bulletin_date(raw: str) -> tuple:
    """
    Read one cell of the bulletin.

    Returns:
        (priority_date, is_current, is_unavailable). The date is None for C and U.

    Raises:
        ValueError: the cell is not a date, C or U. A wrong date is worse than no
        update, so nothing is guessed.
    """
    cell = (raw or "").strip().upper()
    if cell in ("C", "CURRENT"):
        return None, True, False
    if cell in ("U", "UNAVAILABLE"):
        return None, False, True
    match = _DATE.fullmatch(cell)
    if not match or match.group(2) not in _MONTHS:
        raise ValueError(f"Not a bulletin date: {raw!r}")
    year = int(match.group(3))
    if year < 100:
        year += 1900 if year >= 50 else 2000
    return date(year, _MONTHS.index(match.group(2)) + 1, int(match.group(1))), False, False


def date_to_int(d) -> int:
    """
    Convert a date to an integer (days since 1900-01-01) for use in regression models.
    Returns None for null dates.
    """
    if d is None:
        return None
    origin = date(1900, 1, 1)
    return (d - origin).days


def int_to_date(n):
    """
    Convert an integer (days since 1900-01-01) back to a date.
    """
    if n is None:
        return None
    from datetime import timedelta
    return date(1900, 1, 1) + timedelta(days=n)


def calendar_to_fiscal(year: int, month: int) -> tuple:
    """
    Convert a calendar year/month to US fiscal year and fiscal month.
    US fiscal year runs October 1 - September 30.
    FY2026 = October 2025 - September 2026.

    Args:
        year: Calendar year
        month: Calendar month (1-12)

    Returns:
        Tuple of (fiscal_year, fiscal_month) where fiscal_month is 1=Oct, ..., 12=Sep
    """
    if month >= 10:
        fiscal_year = year + 1
        fiscal_month = month - 9  # Oct=1, Nov=2, Dec=3
    else:
        fiscal_year = year
        fiscal_month = month + 3  # Jan=4, Feb=5, ..., Sep=12

    return fiscal_year, fiscal_month
