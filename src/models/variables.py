"""
What else was known when a forecast was made, besides the past cutoffs.

    python -m src.models.variables    # how often each variable has a value

variables() gives one row for each cutoff date in the bulletins. A row may only use what was
public before that bulletin was written. The State Department writes the bulletin for a month
during the month before, so everything else must have been public on the first day of that
month (known_on). tests/test_variables.py checks this.

Each variable, and why it might help:
- gap: days between Dates for Filing and the Final Action Date. The first shows how far the
  State Department expects to get within months.
- waiting: people inside the United States whose priority date is earlier than the cutoff.
  They come first, so many of them slow the cutoff down.
- waiting_next: those with a priority date in the year after the cutoff, who come next.
- limit: employment visas for the fiscal year. The law's minimum, until a bulletin says more.
- unemployment, unemployment_change, growth: see src/pipeline/economy.py.
- republican_president, republican_senate, republican_house: 1 or 0.
- shutdown_days: days without a budget in the past year.
- pause_worldwide, pause_countries: 1 while the government holds back immigrant visas, from
  everywhere or from some countries.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from src.pipeline import economy, inventory
from src.pipeline.codes import EMPLOYMENT
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_number, read

LIMITS = Path("data/raw/visa_limits.csv")
EVENTS = Path("data/raw/events.csv")

MINIMUM = 140_000  # employment visas in a year, by law
HIDDEN = 5  # USCIS hides numbers from 1 to 10. This is about the middle.
OLDEST = 365  # days. An older count of the people waiting is not used.
YEAR = 365.25

DEMAND = ["gap", "waiting", "waiting_next", "limit"]
ECONOMY = ["unemployment", "unemployment_change", "growth"]
POLITICS = ["republican_president", "republican_senate", "republican_house", "shutdown_days",
            "pause_worldwide", "pause_countries"]
VARIABLES = DEMAND + ECONOMY + POLITICS


def load() -> dict:
    """Every source, as saved in this repository."""
    return {
        "bulletins": read(OUTPUT),
        "inventory": pd.read_csv(inventory.OUTPUT, parse_dates=["as_of"]),
        "reports": pd.read_csv(inventory.REPORTS, parse_dates=["as_of", "published"]),
        "economy": pd.read_csv(economy.OUTPUT, parse_dates=["day"]),
        "limits": pd.read_csv(LIMITS),
        "events": pd.read_csv(EVENTS, parse_dates=["start", "end"]),
    }


def known_on(month: int) -> pd.Timestamp:
    """The last day whose news can be in the bulletin for this month (year * 12 + month - 1)."""
    return pd.Timestamp(year=(month - 1) // 12, month=(month - 1) % 12 + 1, day=1)


class Line:
    """The people waiting in one category from one country, in one report."""

    def __init__(self, rows: pd.DataFrame):
        people = (rows["pending"] + HIDDEN * rows["hidden"]).to_numpy(float)
        early = rows["priority"].str.startswith("<").to_numpy(bool)
        starts = pd.to_datetime(rows["priority"].str.lstrip("<") + "-01")
        # Everyone before some year is in one number. Inside those years, nothing can be said.
        self.from_day = starts[early].min().replace(month=1) if early.any() else None
        later = pd.Series(people[~early], starts[~early]).sort_index()
        self.early = people[early].sum()
        self.edges = np.append(later.index, later.index + pd.offsets.MonthBegin(1)).astype("datetime64[D]").astype(float)
        self.people = later.to_numpy()

    def before(self, day: pd.Timestamp) -> float:
        """People with a priority date earlier than this day, spread evenly within a month."""
        if self.from_day is not None and day < self.from_day:
            return np.nan
        n, at = len(self.people), np.datetime64(day, "D").astype(float)
        starts, ends = self.edges[:n], self.edges[n:]
        return self.early + (self.people * np.clip((at - starts) / (ends - starts), 0, 1)).sum()


def _waiting(rows: pd.DataFrame, sources: dict) -> pd.DataFrame:
    reports = sources["reports"].sort_values("as_of")
    people = {key: group for key, group in sources["inventory"].groupby(["as_of", "category", "chargeability"])}
    counted = set(zip(sources["inventory"]["as_of"], sources["inventory"]["category"]))
    countries = set(sources["inventory"]["chargeability"])
    latest, lines, found = {}, {}, []
    for month, category, country, cutoff in zip(rows["month"], rows["category"], rows["chargeability"], rows["priority_date"]):
        if month not in latest:
            day = known_on(month)
            usable = reports[(reports["published"] <= day) & (reports["as_of"] >= day - pd.Timedelta(days=OLDEST))]
            latest[month] = usable["as_of"].iloc[-1] if len(usable) else None
        report = latest[month]
        if report is None or pd.isna(cutoff) or (report, category) not in counted or country not in countries:
            found.append((np.nan, np.nan))
            continue
        key = report, category, country
        if key not in lines:
            lines[key] = Line(people[key]) if key in people else None
        if lines[key] is None:  # nobody is waiting
            found.append((0.0, 0.0))
            continue
        ahead = lines[key].before(cutoff)
        found.append((ahead, lines[key].before(cutoff + pd.DateOffset(years=1)) - ahead))
    return pd.DataFrame(found, columns=["waiting", "waiting_next"], index=rows.index)


def _limit(month: int, limits: pd.DataFrame) -> float:
    year = (month + 3) // 12
    stated = limits[limits["fiscal_year"] == year]
    bulletins = stated["bulletin"].str[:4].astype(int) * 12 + stated["bulletin"].str[5:].astype(int) - 1
    stated = stated[bulletins <= month]  # in order of the bulletins
    if len(stated):
        return stated["employment"].iloc[-1]
    return MINIMUM if year >= 2016 else np.nan  # earlier limits have not been collected


def _politics(day: pd.Timestamp, events: pd.DataFrame) -> dict:
    started = events[events["start"] <= day]
    ends = started["end"].fillna(pd.Timestamp.max)
    now = started[ends > day]
    found = {f"republican_{who}": float((now.loc[now["kind"] == who, "value"] == "R").item())
             for who in ("president", "senate", "house")}
    gaps, year_ago = started["kind"] == "shutdown", day - pd.DateOffset(years=1)
    days = (ends[gaps].clip(upper=day) - started.loc[gaps, "start"].clip(lower=year_ago)).dt.days
    found["shutdown_days"] = float(days.clip(lower=0).sum())
    return found | {kind: float((now["kind"] == kind).any()) for kind in ("pause_worldwide", "pause_countries")}


def variables(sources: dict) -> pd.DataFrame:
    """One row for each cutoff date: its series, its month (year * 12 + month - 1), and VARIABLES."""
    bulletins = sources["bulletins"]
    rows = bulletins[SERIES + ["priority_date"]].assign(month=month_number(bulletins)).dropna(subset="priority_date")

    place = ["category", "chargeability", "month"]
    dates = rows.pivot(index=place, columns="table_type", values="priority_date").reindex(columns=["FAD", "DFF"])
    gap = (dates["DFF"] - dates["FAD"]).dt.days.rename("gap")
    rows = rows.join(gap, on=place)
    rows[["waiting", "waiting_next"]] = _waiting(rows, sources)

    months = {}
    by_day = sources["economy"].set_index("day")
    for month in rows["month"].unique():
        day = known_on(month)
        past = by_day[:day]
        months[month] = ({"limit": _limit(month, sources["limits"])} | _politics(day, sources["events"])
                         | (past.iloc[-1].to_dict() if len(past) else {}))
    rows = rows.join(pd.DataFrame.from_dict(months, orient="index"), on="month")
    rows.loc[~rows["category"].isin(EMPLOYMENT), "limit"] = np.nan  # the family limit is 226,000 every year
    return rows[SERIES + ["month"] + VARIABLES].reset_index(drop=True)


if __name__ == "__main__":
    table = variables(load())
    recent = table[table["month"] >= 2015 * 12 + 9]
    print(f"{len(table):,} cutoff dates, {len(recent):,} since October 2015\n")
    summary = recent[VARIABLES].agg(["min", "median", "max"]).T
    summary.insert(0, "has a value", recent[VARIABLES].notna().mean().map("{:.0%}".format))
    print(summary.to_string(float_format="{:,.1f}".format))
