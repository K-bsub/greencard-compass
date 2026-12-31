"""
The people waiting for an employment green card inside the United States, by priority date.

    python -m src.pipeline.inventory          # read any new report from USCIS
    python -m src.pipeline.inventory --all    # read every report again

USCIS counts the pending green card applications (Form I-485) for each category, country
and month of the priority date. It leaves out people who apply at a consulate, people who
can't apply yet, and all family categories.

data/raw/uscis_i485_inventory/reports.csv lists the reports and when each one came out.
USCIS put its older reports on a new site in 2020 and 2021, so their first day is not known.
For those we add LONGEST_DELAY to the last day they can cover.

Three old reports are left out: January 2011 has a number that can't be read, August 2017 has
no table for the Philippines, and January 2018 puts two years in one column.

The result is data/processed/inventory.csv. Months without anyone waiting are left out.
"hidden" counts the cells where USCIS hides a small number.
"""

import calendar
import csv
import io
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import unquote, urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

FOLDER = Path("data/raw/uscis_i485_inventory")
REPORTS = FOLDER / "reports.csv"
OUTPUT = Path("data/processed/inventory.csv")
LIBRARY = "https://www.uscis.gov/tools/reports-and-studies/immigration-and-citizenship-data?query=eb+inventory&items_per_page=100"
AGENT = {"User-Agent": "visa-data-research/1.0"}
LONGEST_DELAY = 150  # days. The slowest report since 2024 took 147.
MISCOUNT = 0.02  # the share of people that a report's own tables may disagree about

MONTHS = list(calendar.month_name)[1:]
_CATEGORIES = [(re.compile(pattern, re.I), code) for pattern, code in (
    (r"other worker|OTHER \(EW\)", "EB3O"),
    (r"religious", "EB4R"),
    (r"set aside: high", "EB5HU"),
    (r"set aside: infra", "EB5I"),
    (r"set aside: rural", "EB5R"),
    (r"set aside", "EB5SA"),  # May to July 2024: the three set asides in one row
    (r"5th.*unreserved", "EB5U"),
    (r"^1st|based 1st", "EB1"),
    (r"^2nd|based 2nd", "EB2"),
    (r"^3rd|based 3rd", "EB3S"),
    (r"^4th|based 4th", "EB4"),
    (r"^5th", "EB5"),  # until 2019: every kind of EB-5
)]
_COUNTRIES = [(re.compile(pattern, re.I), code) for pattern, code in (
    (r"all other|rest of the world", "ROW"),  # first, because its title also names the others
    (r"china", "CHN"), (r"india", "IND"), (r"mexico", "MEX"), (r"phil[ia]ppines", "PHL"),
)]


def _code(text: str, table: list) -> str:
    for pattern, code in table:
        if pattern.search(text):
            return code
    raise ValueError(f"Unknown label: {text!r}")


def _number(text) -> int:
    text = str(text or "").replace(",", "").strip()
    return 0 if text in ("", "-") else int(float(text))


def as_of(text: str) -> pd.Timestamp:
    """The last day a report can cover. Some only name the month."""
    text = re.sub(r"\s+", " ", text)
    if m := re.search(r"as of ([A-Z][a-z]+) (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})", text, re.I):
        return pd.Timestamp(f"{m[1]} {m[2]}, {m[3]}")
    if m := re.search(r"as of (\d{1,2})/ ?(\d{1,2})/ ?(\d{4})", text, re.I):
        return pd.Timestamp(int(m[3]), int(m[1]), int(m[2]))
    if m := re.search(r"as of ([A-Z][a-z]+),? (\d{4})", text, re.I):
        return pd.Timestamp(f"{m[1]} 1, {m[2]}") + pd.offsets.MonthEnd(0)
    raise ValueError(f"No date in: {text[:200]!r}")


def read_excel(content: bytes) -> tuple[pd.Timestamp, list]:
    """The reports since 2024: one sheet for each country, two for India."""
    import openpyxl

    found, date = [], None
    for sheet in openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True):
        years = None
        for row in sheet.iter_rows(values_only=True):
            first = str(row[0] or "")
            if first.startswith("As of"):
                date = as_of(first)
            elif first.startswith("Country"):
                years = [str(cell).split("-")[-1].strip() for cell in row[4:] if cell]
                if years[0] != "Prior Years" or [int(y) for y in years[1:]] != list(range(int(years[1]), int(years[1]) + 10)):
                    raise ValueError(f"Unexpected years: {years}")
            elif years and len(row) > 3 and row[3] in MONTHS:
                # One row of October 2026 has no country. Each sheet has only one, also in its name.
                category, country = _code(row[1], _CATEGORIES), _code(first or sheet.title, _COUNTRIES)
                for year, cell in zip(years, row[4:]):
                    hidden = str(cell).strip() == "D"
                    month = f"{MONTHS.index(row[3]) + 1:02}"
                    # "<2017-03" is every March before 2017
                    label = f"<{years[1]}-{month}" if year == "Prior Years" else f"{year}-{month}"
                    found.append((category, country, label, 0 if hidden else _number(cell), int(hidden)))
    return date, found


def read_lines(lines) -> tuple[pd.Timestamp, list]:
    """
    The reports until 2019, given as rows of cells: one table for each country and category.

    They start with the same tables for all countries together ("ALL"). Many printed totals
    are wrong, so the check is that the countries add up to those.
    """
    found, date, country, category, years, table = [], None, None, None, None, {}
    for cells in lines:
        text = " ".join(filter(None, cells)).strip()
        first = cells[0].strip()
        if "Inventory" in text and re.search("Based", text) and "updated" not in text:
            country = "ALL" if text.startswith("All ") else _code(text, _COUNTRIES)
            if date is None:
                date = as_of(text)
        elif re.match(r"(\d(st|nd|rd|th) Preference|Other)\b", text, re.I) and not re.search(r"\d{3}", text):
            if table:
                raise ValueError(f"{country} {category}: the table has no end")
            category, years = _code(text, _CATEGORIES), None
        elif not first and re.fullmatch(r"(19|20)\d\d", next(filter(None, cells), "")):
            # The years follow each other. Two reports have a wrong one: 1996 for 1997, 2011 for 2012.
            stated = [int(year) for year in re.findall(r"\d{4}", text)]
            years = [str(year) for year in range(stated[1] - 1, stated[1] - 1 + len(stated))] + ["Total"]
        elif years and (first in MONTHS or re.match(r"(Grand ?)?Tot", first)):
            if first in MONTHS:
                if len(cells[1:]) < len(years) or any(cells[1 + len(years):]):
                    raise ValueError(f"{country} {category}: {cells} does not fit {years}")
                table[first] = {year: _number(cell) for year, cell in zip(years[:-1], cells[1:])}
                continue
            years = None  # the next total is that of all the tables together
            if len(table) != 12:
                raise ValueError(f"{country} {category}: {len(table)} months")
            found += [(category, country, f"{year}-{MONTHS.index(month) + 1:02}", value, 0)
                      for month, values in table.items() for year, value in values.items()]
            table = {}
    if table or len(found) != 36 * 12 * len({priority[:4] for _, _, priority, _, _ in found}):
        raise ValueError("Not 6 categories for all countries and for each of the 5")
    return date, found


def _spread(cells: list) -> list:
    """Where the report merged some cells, their numbers are in the first one: give each its own."""
    cells = [cell if cell is None else cell.replace("\n", " ").strip() for cell in cells]
    for i, cell in enumerate(cells):
        width = next((n for n, other in enumerate(cells[i + 1:]) if other is not None), len(cells) - i - 1) + 1
        if cell and width > 1 and re.fullmatch(r"[\d, ]+", cell) and len(cell.split()) == width:
            cells[i:i + width] = cell.split()
    return [cell or "" for cell in cells]


def pdf_lines(content: bytes) -> list:
    """The rows of a PDF report, and the lines of text between its tables."""
    import pdfplumber  # only for the reports until 2019, so it is in requirements-dev.txt

    lines, columns = [], []
    with pdfplumber.open(io.BytesIO(content)) as document:
        for page in document.pages:
            found, tables = [], page.find_tables()
            for table in tables:
                found += [(row.bbox[1], _spread(cells)) for row, cells in zip(table.rows, table.extract())]
                # the widest row so far on this page or the last one
                columns = max((columns, *(row.cells for row in table.rows)), key=lambda cells: sum(map(bool, cells)))
            for line in page.extract_text_lines():
                middle = (line["top"] + line["bottom"]) / 2
                if any(table.bbox[1] - 1 <= middle <= table.bbox[3] + 1 for table in tables):
                    continue
                cells = [line["text"]]
                if cells[0].split()[0] in (*MONTHS, "Total", "Grand"):  # a row that a page break cut off
                    cells = ["".join(char["text"] for char in line["chars"] if column and
                                     column[0] <= (char["x0"] + char["x1"]) / 2 < column[2]).strip() for column in columns]
                found.append((line["top"], cells))
            for _, cells in sorted(found, key=lambda pair: pair[0]):
                if cells[0] == "Septembe" and cells[1].startswith("r"):  # January 2017
                    cells = ["September", cells[1][1:].strip(), *cells[2:]]
                if any(cells):
                    lines.append(cells)
    return lines


def parse(name: str, content: bytes) -> pd.DataFrame:
    if name.endswith(".xlsx"):
        date, rows = read_excel(content)
    elif name.endswith(".csv"):
        date, rows = read_lines(filter(None, csv.reader(io.StringIO(content.decode("cp1252")))))
    else:
        date, rows = read_lines(pdf_lines(content))
    table = pd.DataFrame(rows, columns=["category", "chargeability", "priority", "pending", "hidden"])
    # "Available" and "Awaiting Availability" are two rows of one queue
    table = table.groupby(["category", "chargeability", "priority"], as_index=False).sum()
    everyone = table["chargeability"] == "ALL"
    if everyone.any():
        keys = ["category", "priority"]
        apart = table[~everyone].groupby(keys)["pending"].sum().sub(table[everyone].set_index(keys)["pending"], fill_value=0)
        if apart.abs().sum() > MISCOUNT * table.loc[everyone, "pending"].sum():
            raise ValueError(f"{name}: the countries differ from the total by {apart.abs().sum():,.0f} people")
        table = table[~everyone]
    if set(table["chargeability"]) != {"ROW", "CHN", "IND", "MEX", "PHL"}:
        raise ValueError(f"{name}: countries {sorted(set(table['chargeability']))}")
    table.insert(0, "as_of", date)
    return table[(table["pending"] > 0) | (table["hidden"] > 0)]


def _read_file(name: str) -> pd.DataFrame:
    return parse(name, (FOLDER / name).read_bytes())


def published(last_modified: str, date: pd.Timestamp) -> pd.Timestamp:
    """The day a report was put online, or a safe guess for those that moved to a new site."""
    day = pd.Timestamp(parsedate_to_datetime(last_modified).date())
    return day if date.year >= 2024 else date + pd.Timedelta(days=LONGEST_DELAY)


def new_links(known) -> list[str]:
    page = requests.get(LIBRARY, headers=AGENT, timeout=60)
    page.raise_for_status()
    links = {urljoin(LIBRARY, a["href"]) for a in BeautifulSoup(page.text, "lxml").find_all("a", href=True)
             if re.search(r"/eb_inventory_[^/]*\.xlsx$", a["href"])}
    if not links:
        raise ValueError("The USCIS page lists no inventory. Has it changed?")
    return sorted(links - set(known))


def main() -> None:
    reports = pd.read_csv(REPORTS, parse_dates=["as_of", "published"])
    again = "--all" in sys.argv[1:]
    old = None if again else pd.read_csv(OUTPUT, parse_dates=["as_of"])
    urls = list(reports["url"]) if again else []
    fresh = new_links(reports["url"])
    dates = {}
    for url in urls + fresh:
        name = unquote(url.split("/")[-1])
        if not (FOLDER / name).exists() or url in fresh:
            answer = requests.get(url, headers=AGENT, timeout=60)
            answer.raise_for_status()
            (FOLDER / name).write_bytes(answer.content)
            dates[url] = answer.headers["Last-Modified"]
            time.sleep(1)
    names = [unquote(url.split("/")[-1]) for url in urls + fresh]
    if not names:
        print("No new report")
        return
    with ProcessPoolExecutor(4) as pool:
        tables = list(pool.map(_read_file, names))
    for url, table in zip(urls + fresh, tables):
        if url in fresh:
            date = table["as_of"].iloc[0]
            reports.loc[len(reports)] = [date, published(dates[url], date), url]
    save(pd.concat([t for t in [old, *tables] if t is not None]), reports)


def save(table: pd.DataFrame, reports: pd.DataFrame) -> None:
    keys = ["as_of", "category", "chargeability", "priority"]
    if table.duplicated(keys).any() or reports["as_of"].duplicated().any():
        raise ValueError("The same report was read twice")
    reports.sort_values("as_of").to_csv(REPORTS, index=False, lineterminator="\n")
    table.sort_values(keys).to_csv(OUTPUT, index=False, lineterminator="\n")
    print(f"Saved {len(reports)} reports, {len(table):,} rows, up to {reports['as_of'].max():%B %d, %Y}")


if __name__ == "__main__":
    main()
