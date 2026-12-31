"""
Write data/raw/bulletins/history_final_action.csv: Final Action Dates from October 1991,
the first month of the current visa categories, to September 2014.

    python -m src.pipeline.import_history

This was run once. It needs files that are not in the repository, saved from
travel.state.gov into data/raw/history:
- The State Department's ten history tables (PDF), one for family and one for employment
  in each country group. docs/data-sources.md has the links.
- Some original bulletins (HTML), to check them. Where the two differ, the bulletin is used.

It also adds the two rows that our bulletins of October 2014 to September 2015 lack.
"""

import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pdfplumber
from bs4 import BeautifulSoup

from src.pipeline.load_bulletins import CELL, KNOWN_GAPS, MONTH, SERIES
from src.utils.date_utils import parse_bulletin_date

FOLDER = Path("data/raw/history")
OUTPUT = Path("data/raw/bulletins/history_final_action.csv")
FIRST, LAST = 1991 * 12 + 9, 2014 * 12 + 8  # October 1991, September 2014
LACKING = ("EB4R", "EB5RC")  # in our bulletins of the year after

_MONTHS = ("Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep")
_COUNTRIES = {"China": "CHN", "India": "IND", "Mexico": "MEX", "Philippines": "PHL"}
_FAMILY = ("F1", "F2A", "F2B", "F3", "F4")
# The order of the columns until fiscal year 2015. "5th (Targeted Employment Areas)" and "5th Pilot
# Programs" became "Non-Regional Center" and "Regional Center" in the tables of the next year.
_EMPLOYMENT = ("EB1", "EB2", "EB3S", "EB3A", "EB3O", "EB4", "EB4R", "EB5NR", "EB5RC")

_FAMILY_ROWS = {"1st": "F1", "2A": "F2A", "2A*": "F2A", "2B": "F2B", "3rd": "F3", "4th": "F4",
                **{name: name for name in _FAMILY}}
_EMPLOYMENT_ROWS = {
    "1st": "EB1", "2nd": "EB2", "3rd": "EB3S", "Schedule A Workers": "EB3A", "Other Workers": "EB3O",
    "4th": "EB4", "Certain Religious Workers": "EB4R", "5th": "EB5NR", "5th Pilot Programs": "EB5RC",
}
# Rows of the bulletins that the tables don't have, or have as "5th"
_OTHER_ROWS = ("Targeted Employment Areas", "Iraqi & Afghani Translators")


def read_tables(path: Path) -> dict:
    """{(month, category, country): cell} of one PDF. A dash means that the row did not exist."""
    country = next((code for name, code in _COUNTRIES.items() if name in path.name), "ROW")
    columns = _EMPLOYMENT if path.name.startswith("Employment") else _FAMILY
    with pdfplumber.open(path) as pdf:
        lines = [line for page in pdf.pages for line in (page.extract_text() or "").split("\n")]
    cells, year = {}, None
    for line in lines:
        if heading := re.search(r"\bFY-(\d{4})\b", line):
            year = int(heading.group(1))
        row = re.match(r"(Oct|Nov|Dec|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep)[a-z]*\.?\s+((?:C|U|-|\d).*)", line)
        if not row or year > 2015:
            continue
        values = row.group(2).split()
        if len(values) != len(columns):
            raise ValueError(f"{path.name}, FY-{year}: {len(values)} values in {line!r}")
        k = _MONTHS.index(row.group(1))
        month = (year - 1) * 12 + 9 + k
        for category, value in zip(columns, values):
            if (month, category, country) in cells:
                raise ValueError(f"{path.name}: two rows for {line!r}")
            cells[month, category, country] = value
    if len(cells) != 24 * 12 * len(columns):
        raise ValueError(f"{path.name}: {len(cells)} values, expected {24 * 12 * len(columns)}")
    return {key: value for key, value in cells.items() if value != "-"}


def read_old_page(path: Path) -> dict:
    """The same, from an original bulletin with the layout used before October 2015."""
    page = BeautifulSoup(path.read_bytes(), "lxml")
    title = re.fullmatch(r"Visa Bulletin for (\w+ \d{4})", " ".join(page.title.get_text().split()), re.I)
    month = datetime.strptime(title.group(1), "%B %Y")
    cells = {}
    for table in page.find_all("table"):
        rows = [[" ".join(cell.get_text(" ", strip=True).split()) for cell in row.find_all(["td", "th"])]
                for row in table.find_all("tr")]
        if table.find("table") or not rows or "INDIA" not in rows[0]:
            continue
        labels = _FAMILY_ROWS if "Family" in rows[0][0] + rows[1][0] else _EMPLOYMENT_ROWS
        countries = ["ROW" if name.startswith("All Charge") else
                     next((code for key, code in _COUNTRIES.items() if name.upper().startswith(key.upper())), None)
                     for name in rows[0][1:]]
        # In some years one row stands for both kinds of EB-5
        both = [row[1:] for row in rows if row[0].startswith("5th Targeted")]
        rows = [row for row in rows if not row[0].startswith("5th Targeted")]
        rows += [[label, *values] for values in both for label in ("5th", "5th Pilot Programs")]
        for label, *values in rows[1:]:
            if label not in labels:
                if any(values) and not label.startswith(_OTHER_ROWS):
                    raise ValueError(f"{path.name}: unknown row {label!r}")
                continue
            for country, value in zip(countries, values, strict=True):
                if country:  # the Dominican Republic had a column in some years
                    cells[month.year * 12 + month.month - 1, labels[label], country] = value
    if len(cells) < 40:
        raise ValueError(f"{path.name}: only {len(cells)} values")
    return cells


def main() -> None:
    cells = {}
    tables = sorted(FOLDER.glob("*.pdf"))
    for path in tables:
        found = read_tables(path)
        if cells.keys() & found.keys():
            raise ValueError(f"{path.name} repeats another table")
        cells |= found
    if len(tables) != 10:
        raise ValueError(f"Expected 10 tables, found {len(tables)}")
    values = {key: parse_bulletin_date(value) for key, value in cells.items()}

    for path in sorted(FOLDER.glob("*.html")):
        page = read_old_page(path)
        changes = 0
        for key, value in page.items():
            value = parse_bulletin_date(value)
            if values.get(key) != value:
                changes += 1
                print(f"  {key[1]} {key[2]}: the table has {_show(values.get(key))}, the bulletin {_show(value)}")
            values[key] = value
        print(f"{path.stem}: {len(page)} values, {changes} different")

    rows = [{"bulletin_year": month // 12, "bulletin_month": month % 12 + 1, "table_type": "FAD",
             "category": category, "chargeability": country, **dict(zip(CELL, value))}
            for (month, category, country), value in values.items()
            if (FIRST <= month <= LAST or (month > LAST and category in LACKING))
            and (month, "FAD", category, country) not in KNOWN_GAPS]
    df = pd.DataFrame(rows).sort_values(MONTH + SERIES)
    df.to_csv(OUTPUT, index=False, lineterminator="\n")
    print(f"{len(df):,} values written to {OUTPUT}")


def _show(value: tuple | None) -> str:
    if value is None:
        return "nothing"
    day, current, _ = value
    return day.isoformat() if isinstance(day, date) else "C" if current else "U"


if __name__ == "__main__":
    main()
