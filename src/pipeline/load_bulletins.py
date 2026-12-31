"""
Build data/processed/bulletin_timeseries.csv, the cutoff dates of every bulletin.

    python -m src.pipeline.load_bulletins            # add new bulletins
    python -m src.pipeline.load_bulletins --check    # say what would change, write nothing

October 2015 onward comes from armanckeser/visa-bulletin-data (CC0). The 12 bulletins
before it come from data/raw/bulletins/fy2015_final_action.csv, which this project read
from travel.state.gov in March 2026.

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
from src.utils.date_utils import calendar_to_fiscal

OUTPUT = Path("data/processed/bulletin_timeseries.csv")
SOURCE_NOTE = Path("data/processed/bulletin_source.json")
EARLY = Path("data/raw/bulletins/fy2015_final_action.csv")

REPO = "armanckeser/visa-bulletin-data"
SOURCE_FILE = "data/visa_bulletin.csv"
HEADERS = {"User-Agent": "visa-data-research/1.0"}

SERIES = ["table_type", "category", "chargeability"]
MONTH = ["bulletin_year", "bulletin_month"]
CELL = ["priority_date", "is_current", "is_unavailable"]
COLUMNS = [*MONTH, "fiscal_year", "fiscal_month", *SERIES, *CELL, "delta_days"]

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
        if cells != len(rows) * len(columns):
            raise BulletinError(f"{month_name(number)}: the {kind} {table} table has empty cells")


def check_update(old: pd.DataFrame, new: pd.DataFrame) -> int:
    """Past bulletins are unchanged, and new ones look like the last. Returns how many are new."""
    key = SERIES + MONTH
    both = old[key + CELL].merge(new[key + CELL], on=key, how="left", suffixes=("", "_new"), indicator=True)
    changed = both["_merge"] != "both"
    for column in CELL:
        a, b = both[column], both[f"{column}_new"]
        changed |= (a != b) & ~(a.isna() & b.isna())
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


def build(csv_text: str, early: pd.DataFrame) -> pd.DataFrame:
    df = pd.concat([early, convert(csv_text)], ignore_index=True)
    check(df)
    fiscal = [calendar_to_fiscal(y, m) for y, m in zip(df["bulletin_year"], df["bulletin_month"])]
    df["fiscal_year"], df["fiscal_month"] = zip(*fiscal)
    return with_movement(df)[COLUMNS]


def update(accept_changes: bool = False, write: bool = True) -> str:
    commit, text = fetch()
    new = build(text, read(EARLY))
    latest = month_name(month_number(new).max())
    if OUTPUT.exists() and not accept_changes:
        added = check_update(read(OUTPUT), new)
        if not added:
            return f"No new bulletin. The latest is {latest}."
        message = f"{added} new bulletin(s). The latest is {latest}."
    else:
        message = f"Built from {month_name(month_number(new).min())} to {latest}, {len(new):,} cells."
    if write:
        new.to_csv(OUTPUT, index=False, lineterminator="\n")
        note = {"source": f"https://github.com/{REPO}", "commit": commit, "latest_bulletin": latest}
        SOURCE_NOTE.write_text(json.dumps(note, indent=2) + "\n", encoding="utf-8", newline="\n")
    return message


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add new Visa Bulletins to the data")
    parser.add_argument("--check", action="store_true", help="write nothing")
    parser.add_argument("--accept-changes", action="store_true",
                        help="allow changes to past bulletins, after you have compared them yourself")
    args = parser.parse_args()
    print(update(accept_changes=args.accept_changes, write=not args.check))
