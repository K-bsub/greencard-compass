"""
Build data/processed/bulletin_timeseries.csv, the cutoff dates of every bulletin.

    python -m src.pipeline.load_bulletins            # add new bulletins
    python -m src.pipeline.load_bulletins --check    # say what would change, write nothing

October 2015 onward comes from armanckeser/visa-bulletin-data (CC0). Two files in
data/raw/bulletins have the years before:
- history_final_action.csv: October 1991 to September 2014, see import_history.py
- fy2015_final_action.csv: the 12 bulletins after that, read from travel.state.gov in March 2026

Bulletins that you saved from your browser, data/raw/bulletins/*.html, are the backup. They
fill in months that the source does not have yet, and check the months that it has.

The update stops, and writes nothing, if the source has an unknown code, a cell that is
not a date, C or U, a missing month, a table with other rows or columns than the month
before, or a change to a past bulletin.
"""

import argparse
import io
import json
import subprocess
import time
from pathlib import Path

import pandas as pd
import requests

from src.pipeline.codes import COUNTRIES, EMPLOYMENT, FAMILY
from src.pipeline.parse_bulletin_page import read_page
from src.utils.date_utils import calendar_to_fiscal

OUTPUT = Path("data/processed/bulletin_timeseries.csv")
SOURCE_NOTE = Path("data/processed/bulletin_source.json")
EARLY = [Path("data/raw/bulletins/history_final_action.csv"), Path("data/raw/bulletins/fy2015_final_action.csv")]
SAVED = Path("data/raw/bulletins")

REPO = "armanckeser/visa-bulletin-data"
SOURCE_FILE = "data/visa_bulletin.csv"
HEADERS = {"User-Agent": "visa-data-research/1.0"}

SERIES = ["table_type", "category", "chargeability"]
MONTH = ["bulletin_year", "bulletin_month"]
CELL = ["priority_date", "is_current", "is_unavailable"]
COLUMNS = [*MONTH, "fiscal_year", "fiscal_month", *SERIES, *CELL, "delta_days"]

# (month, table, category, country). The history table has July 1997 here, five years later.
KNOWN_GAPS = {(1992 * 12 + 3, "FAD", "EB2", "PHL")}

_TABLES = {"final_action": "FAD", "dates_for_filing": "DFF"}
_COUNTRIES = {"ROW": "ROW", "CN": "CHN", "IN": "IND", "MX": "MEX", "PH": "PHL",
              "SV_GT_HN": "NCA", "VN": "VNM"}
_CATEGORIES = {
    "EB1": "EB1", "EB2": "EB2", "EB3": "EB3S", "EW": "EB3O", "EB4": "EB4", "EB4_RW": "EB4R",
    "EB5_UNRESERVED": "EB5U", "EB5_RURAL": "EB5R", "EB5_HIGH_UNEMPLOYMENT": "EB5HU",
    "EB5_INFRASTRUCTURE": "EB5I", "EB5_NON_REGIONAL_CENTER": "EB5NR",
    "EB5_REGIONAL_CENTER": "EB5RC", "EB5_TEA_REGIONAL_PILOT": "EB5TEA",
    "EB5_UNRESERVED_I5_R5": "EB5UR", **{code: code for code in FAMILY},
}


class BulletinError(ValueError):
    """The new data can't be trusted. Nothing is written."""


def _names(values) -> str:
    return ", ".join(sorted(map(str, values)))


def month_number(df: pd.DataFrame) -> pd.Series:
    """Months since year 0, so that consecutive bulletins differ by 1."""
    return df["bulletin_year"] * 12 + df["bulletin_month"] - 1


def month_name(number: int) -> str:
    return f"{number // 12}-{number % 12 + 1:02d}"


# --- Reading the sources -------------------------------------------------------------

def fetch(attempts: int = 4) -> tuple[str, str]:
    """The source's latest commit, and its data file at that commit."""
    for attempt in range(1, attempts + 1):
        try:
            # Not GitHub's API: its limit without a token is shared by everyone on GitHub Actions
            refs = subprocess.run(["git", "ls-remote", f"https://github.com/{REPO}", "HEAD"],
                                  capture_output=True, text=True, check=True, timeout=60)
            commit = refs.stdout.split()[0]
            data = requests.get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{SOURCE_FILE}",
                                headers=HEADERS, timeout=30)
            data.raise_for_status()
            return commit, data.text
        except (requests.RequestException, subprocess.SubprocessError, IndexError) as error:
            if attempt == attempts:
                raise BulletinError(f"The source could not be reached: {error}") from error
            time.sleep(10 * attempt)


def convert(csv_text: str) -> pd.DataFrame:
    """The source's rows in this project's codes and columns."""
    raw = pd.read_csv(io.StringIO(csv_text), dtype=str, keep_default_na=False)
    for column, known in (("chart", _TABLES), ("category", _CATEGORIES), ("country", _COUNTRIES),
                          ("status", {"date", "current", "unavailable"})):
        unknown = set(raw[column]) - set(known)
        if unknown:
            raise BulletinError(f"Unknown {column} in the source: {_names(unknown)}")
    if not raw["bulletin"].str.fullmatch(r"\d{4}-(0[1-9]|1[0-2])").all():
        raise BulletinError("A bulletin month in the source is not YYYY-MM")

    dated = raw["status"] == "date"
    dates = pd.to_datetime(raw["date"].where(dated), format="%Y-%m-%d", errors="coerce")
    wrong = (dated & dates.isna()) | (~dated & (raw["date"] != ""))
    if wrong.any():
        raise BulletinError(f"Unreadable date in the source: {raw[wrong].iloc[0].to_dict()}")

    category = raw["category"].map(_CATEGORIES)
    # From June 2022 the bulletins have one row, "5th Unreserved (including C5, T5, I5, R5)".
    # The source files it under the code of a row that only May 2022 had.
    category = category.mask((category == "EB5UR") & (raw["bulletin"] > "2022-05"), "EB5U")

    return pd.DataFrame({
        "bulletin_year": raw["bulletin"].str[:4].astype(int),
        "bulletin_month": raw["bulletin"].str[5:].astype(int),
        "table_type": raw["chart"].map(_TABLES),
        "category": category,
        "chargeability": raw["country"].map(_COUNTRIES),
        "priority_date": dates,
        "is_current": raw["status"] == "current",
        "is_unavailable": raw["status"] == "unavailable",
    })


def read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, parse_dates=["priority_date"])


def saved_pages(folder: Path) -> pd.DataFrame:
    """The bulletins that were saved from a browser."""
    records = []
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in (".mhtml", ".mht"):
            raise BulletinError(f"{path.name}: save the page again as 'Webpage, HTML Only'")
        if path.suffix.lower() in (".html", ".htm"):
            try:
                records += read_page(path)
            except ValueError as error:
                raise BulletinError(f"{path.name}: {error}") from error
    df = pd.DataFrame(records, columns=[*MONTH, *SERIES, *CELL])
    df["priority_date"] = pd.to_datetime(df["priority_date"])
    # The same page saved twice is fine. Two versions of one month stop at check().
    return df.drop_duplicates()


# --- Checks --------------------------------------------------------------------------

def _shape(df: pd.DataFrame) -> dict:
    """The rows and columns of each table of each month: {(month, table, kind): (rows, columns)}."""
    kind = df["category"].isin(EMPLOYMENT).map({True: "employment", False: "family"})
    groups = df.assign(n=month_number(df), kind=kind).groupby(["n", "table_type", "kind"])
    return {key: (frozenset(g["category"]), frozenset(g["chargeability"]), len(g)) for key, g in groups}


def check(df: pd.DataFrame) -> None:
    """Every table is complete, and every cell is possible."""
    if df.duplicated(SERIES + MONTH).any():
        raise BulletinError("Two values for one cell")
    states = df["priority_date"].notna().astype(int) + df["is_current"] + df["is_unavailable"]
    if (states != 1).any():
        raise BulletinError("A cell is not exactly one of: a date, Current, Unavailable")
    unknown = (set(df["category"]) - {*EMPLOYMENT, *FAMILY}) | (set(df["chargeability"]) - {*COUNTRIES})
    if unknown:
        raise BulletinError(f"Unknown codes: {_names(unknown)}")

    dated = df.dropna(subset=["priority_date"])
    cutoff = dated["priority_date"].dt.year * 12 + dated["priority_date"].dt.month - 1
    impossible = dated[(cutoff > month_number(dated)) | (dated["priority_date"].dt.year < 1970)]
    if len(impossible):
        raise BulletinError(f"Impossible cutoff: {impossible.iloc[0][SERIES + MONTH + CELL[:1]].to_dict()}")

    months = sorted(set(month_number(df)))
    missing = set(range(months[0], months[-1] + 1)) - set(months)
    if missing:
        raise BulletinError(f"Missing bulletins: {_names(map(month_name, missing))}")
    for (number, table, kind), (rows, columns, cells) in _shape(df).items():
        gaps = sum(gap[:2] == (number, table) and gap[2] in rows for gap in KNOWN_GAPS)
        if cells != len(rows) * len(columns) - gaps:
            raise BulletinError(f"{month_name(number)}: the {kind} {table} table has empty cells")


def _different(both: pd.DataFrame) -> pd.Series:
    """Rows of a merge whose two values differ, or that only one side has."""
    changed = both["_merge"] != "both"
    for column in CELL:
        a, b = both[column], both[f"{column}_new"]
        changed |= (a != b) & ~(a.isna() & b.isna())
    return changed


def add_saved(base: pd.DataFrame, pages: pd.DataFrame) -> pd.DataFrame:
    """Add the saved bulletins that base lacks. The others must be the same as in base."""
    key = SERIES + MONTH
    known = month_number(pages).isin(set(month_number(base)))
    same_months = base[month_number(base).isin(set(month_number(pages)))]
    both = same_months[key + CELL].merge(pages.loc[known, key + CELL], on=key, how="outer",
                                         suffixes=("", "_new"), indicator=True)
    wrong = both[_different(both)]
    if len(wrong):
        raise BulletinError(
            f"The source and the page you saved differ in {len(wrong)} cells, first "
            f"{wrong.iloc[0][key].to_dict()}. If the official bulletin was corrected, save its page again.")
    return pd.concat([base, pages[~known]], ignore_index=True) if (~known).any() else base


def check_update(old: pd.DataFrame, new: pd.DataFrame) -> int:
    """Past bulletins are unchanged, and new ones look like the last. Returns how many are new."""
    key = SERIES + MONTH
    both = old[key + CELL].merge(new[key + CELL], on=key, how="left", suffixes=("", "_new"), indicator=True)
    changed = _different(both)
    if changed.any():
        first = both[changed].iloc[0][key].to_dict()
        raise BulletinError(f"{changed.sum()} cells of past bulletins changed or disappeared, first {first}")

    last = month_number(old).max()
    added = new[month_number(new) > last]
    if len(new) - len(old) != len(added):
        raise BulletinError("The source has new cells in past bulletins")
    before = {key[1:]: value for key, value in _shape(old).items() if key[0] == last}
    for number in sorted(set(month_number(added))):
        now = {key[1:]: value for key, value in _shape(added).items() if key[0] == number}
        if now != before:
            raise BulletinError(f"{month_name(number)} has other rows or columns than the month before")
    return month_number(added).nunique()


# --- Building the file ---------------------------------------------------------------

def with_movement(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add delta_days: days since the cutoff of the month before, negative if it moved back.
    It is empty after a month that was Current or Unavailable, or that had no such row.
    """
    df = df.sort_values(SERIES + MONTH).reset_index(drop=True)
    groups = df.assign(n=month_number(df)).groupby(SERIES)
    days = groups["priority_date"].diff().dt.days
    df["delta_days"] = days.where(groups["n"].diff() == 1).astype("Int64")
    return df


def build(base: pd.DataFrame, pages: pd.DataFrame | None = None) -> pd.DataFrame:
    df = base if pages is None else add_saved(base, pages)
    df = df[[*MONTH, *SERIES, *CELL]].reset_index(drop=True)
    check(df)
    fiscal = [calendar_to_fiscal(y, m) for y, m in zip(df["bulletin_year"], df["bulletin_month"])]
    df["fiscal_year"], df["fiscal_month"] = zip(*fiscal)
    return with_movement(df)[COLUMNS]


def update(accept_changes: bool = False, write: bool = True) -> str:
    old = read(OUTPUT) if OUTPUT.exists() else None
    pages = saved_pages(SAVED)
    note = {"source": f"https://github.com/{REPO}"}
    try:
        note["commit"], text = fetch()
        base = pd.concat([*map(read, EARLY), convert(text)], ignore_index=True)
    except BulletinError as error:
        # The backup must work without the source: add the saved bulletin to what we have
        if old is None or not (month_number(pages) > month_number(old).max()).any():
            raise
        print(f"Using only the saved pages. {error}")
        note = json.loads(SOURCE_NOTE.read_text(encoding="utf-8"))
        base = old
    new = build(base, pages)

    latest = month_name(month_number(new).max())
    if old is not None and not accept_changes:
        added = check_update(old, new)
        if not added:
            return f"No new bulletin. The latest is {latest}."
        message = f"{added} new bulletin(s). The latest is {latest}."
    else:
        message = f"Built from {month_name(month_number(new).min())} to {latest}, {len(new):,} cells."
    if write:
        new.to_csv(OUTPUT, index=False, lineterminator="\n")
        note["latest_bulletin"] = latest
        SOURCE_NOTE.write_text(json.dumps(note, indent=2) + "\n", encoding="utf-8", newline="\n")
    return message


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add new Visa Bulletins to the data")
    parser.add_argument("--check", action="store_true", help="write nothing")
    parser.add_argument("--accept-changes", action="store_true",
                        help="allow changes to past bulletins, after you have compared them yourself")
    args = parser.parse_args()
    print(update(accept_changes=args.accept_changes, write=not args.check))
