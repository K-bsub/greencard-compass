"""
Utility functions for parsing and handling Visa Bulletin date values.

The Visa Bulletin uses three special values in addition to actual dates:
  - 'C' : Current -- no backlog; all applicants in this category/country may proceed
  - 'U' : Unavailable -- no visas available in this category for this country
  - An actual date string (e.g., '01JAN18', '01JAN2018', '01-JAN-18')
"""

from datetime import date
from dateutil import parser as dateutil_parser
import re


# Sentinel date used to represent "Current" (very far future, so priority date
# comparisons always evaluate as "current is ahead of any real priority date")
CURRENT_SENTINEL = date(9999, 12, 31)

# Sentinel for "Unavailable" -- no visas available
UNAVAILABLE_SENTINEL = None


def parse_bulletin_date(raw: str) -> tuple:
    """
    Parse a raw date string from the Visa Bulletin into a structured tuple.

    Args:
        raw: Raw string from the bulletin table cell (e.g., '01JAN18', 'C', 'U', 'c', 'u')

    Returns:
        Tuple of (priority_date, is_current, is_unavailable) where:
          - priority_date: datetime.date or None
          - is_current: True if the cell value was 'C'
          - is_unavailable: True if the cell value was 'U'
    """
    if raw is None:
        return None, False, True

    cleaned = raw.strip().upper()

    if cleaned in ("C", "CURRENT"):
        return CURRENT_SENTINEL, True, False

    if cleaned in ("U", "UNAVAILABLE", "UNAV"):
        return UNAVAILABLE_SENTINEL, False, True

    # Try to parse as date -- DOS uses formats like '01JAN18', '01JAN2018', '01-JAN-2018'
    # Normalize: insert space between day and month for dateutil
    normalized = re.sub(r"(\d{1,2})([A-Z]{3})", r"\1 \2", cleaned)
    try:
        parsed = dateutil_parser.parse(normalized, dayfirst=True)
        return parsed.date(), False, False
    except (ValueError, OverflowError):
        pass

    return None, False, True  # Treat unparseable as unavailable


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
