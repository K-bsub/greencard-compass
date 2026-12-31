"""
The categories and countries of the Visa Bulletin.

Every row label and column header the bulletin has used since October 2015 is matched
here. Anything else raises an error, because a guess could put a date in the wrong row.
"""

import re

EMPLOYMENT = {
    "EB1": "EB-1 Priority workers",
    "EB2": "EB-2 Advanced degree or exceptional ability",
    "EB3S": "EB-3 Skilled workers and professionals",
    "EB3O": "EB-3 Other workers",
    "EB3A": "EB-3 Schedule A workers (2005 to 2007)",
    "EB4": "EB-4 Special immigrants",
    "EB4R": "EB-4 Certain religious workers",
    "EB5U": "EB-5 Unreserved",
    "EB5R": "EB-5 Set aside: rural",
    "EB5HU": "EB-5 Set aside: high unemployment",
    "EB5I": "EB-5 Set aside: infrastructure",
    # The rows that the EB-5 law of 2022 replaced
    "EB5NR": "EB-5 Non-regional center (until April 2022)",
    "EB5RC": "EB-5 Regional center (until April 2022)",
    "EB5UR": "EB-5 Unreserved, regional center (May 2022 only)",
    "EB5TEA": "EB-5 Targeted areas and regional centers (October 2015 only)",
}
FAMILY = {
    "F1": "F1 Unmarried sons and daughters of US citizens",
    "F2A": "F2A Spouses and children of permanent residents",
    "F2B": "F2B Unmarried sons and daughters (21 or older) of permanent residents",
    "F3": "F3 Married sons and daughters of US citizens",
    "F4": "F4 Brothers and sisters of adult US citizens",
}
CATEGORIES = {**EMPLOYMENT, **FAMILY}

COUNTRIES = {
    "ROW": "All other countries",
    "CHN": "China (mainland born)",
    "IND": "India",
    "MEX": "Mexico",
    "PHL": "Philippines",
    "NCA": "El Salvador, Guatemala and Honduras",
    "VNM": "Vietnam",
}

TABLES = {"FAD": "Final Action Dates", "DFF": "Dates for Filing"}

_ROWS = [(re.compile(pattern, re.I), code) for pattern, code in (
    (r"1st", "EB1"),
    (r"2nd", "EB2"),
    (r"3rd", "EB3S"),
    (r"Other Workers", "EB3O"),
    (r"4th", "EB4"),
    (r"Certain Religious Workers", "EB4R"),
    (r"5th Unreserved \(including C5, T5, I5, R5(, NU, RU)?\)", "EB5U"),
    (r"5th Unreserved \(C5, T5, and all others\)", "EB5U"),
    (r"5th Unreserved \(I5 and R5\)", "EB5UR"),
    (r"5th Set Aside: \(?Rural\b.*", "EB5R"),
    (r"5th Set Aside: \(?High Unemployment\b.*", "EB5HU"),
    (r"5th Set Aside: \(?Infrastructure\b.*", "EB5I"),
    (r"5th Non-Regional Center \(C5 and T5\)", "EB5NR"),
    (r"5th Regional Center \(I5 and R5\)", "EB5RC"),
    (r"5th Targeted Employment Areas/ ?Regional Centers and Pilot Programs", "EB5TEA"),
    (r"F1", "F1"), (r"F2A", "F2A"), (r"F2B", "F2B"), (r"F3", "F3"), (r"F4", "F4"),
)]
_COLUMNS = [(re.compile(pattern, re.I), code) for pattern, code in (
    (r"All Chargeability Areas Except Those Listed", "ROW"),
    (r"China ?- ?mainland born", "CHN"),
    (r"India", "IND"),
    (r"Mexico", "MEX"),
    (r"Philippines", "PHL"),
    (r"El Salvador Guatemala Honduras", "NCA"),
    (r"Vietnam", "VNM"),
)]


def _match(text: str, patterns: list, what: str) -> str:
    text = " ".join(text.split())
    for pattern, code in patterns:
        if pattern.fullmatch(text):
            return code
    raise ValueError(f"Unknown {what} in the bulletin: {text!r}")


def category_of(label: str) -> str:
    """The category code of a row label."""
    return _match(label, _ROWS, "row")


def country_of(header: str) -> str:
    """The country code of a column header."""
    return _match(header, _COLUMNS, "column")
