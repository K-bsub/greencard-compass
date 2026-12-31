"""
Unemployment and economic growth, as they were known at the time.

    python -m src.pipeline.economy    # add the months that are missing

These numbers are revised for years. A test of past forecasts must use the first versions,
because nobody knew the later ones yet. The Federal Reserve Bank of St. Louis keeps every
version in ALFRED (https://alfred.stlouisfed.org), and gives them without a key.

One row in data/processed/economy.csv is what was public on the first day of a month:
- unemployment: the latest unemployment rate, in percent
- unemployment_change: that rate minus the rate a year before, in points
- growth: the latest growth of the economy in a quarter, in percent per year
"""

import io
import time
from pathlib import Path

import pandas as pd
import requests

OUTPUT = Path("data/processed/economy.csv")
URL = "https://alfred.stlouisfed.org/graph/alfredgraph.csv"
AGENT = {"User-Agent": "visa-data-research/1.0"}
FIRST = "1992-01-01"  # GDP replaced GNP as the main measure in December 1991
BATCH = 12  # the site gives no more versions at once
WAIT = 2  # seconds between requests, as its robots.txt asks
YEARS_BACK = 3


def versions(series: str, days: list[pd.Timestamp]) -> pd.DataFrame:
    """One column for each day, with the values that were public then."""
    n = len(days)
    answer = requests.get(URL, headers=AGENT, timeout=60, params={
        "id": ",".join([series] * n),
        "vintage_date": ",".join(f"{day:%Y-%m-%d}" for day in days),
        "cosd": ",".join([f"{days[0] - pd.DateOffset(years=YEARS_BACK):%Y-%m-%d}"] * n)})
    answer.raise_for_status()
    table = pd.read_csv(io.StringIO(answer.text), index_col=0, parse_dates=True)
    if table.shape[1] != n:
        raise ValueError(f"{series}: asked for {n} versions, got {table.shape[1]}")
    table.columns = days
    return table.apply(pd.to_numeric, errors="coerce")


def known(day: pd.Timestamp, rate: pd.Series, output: pd.Series) -> dict:
    """What one day's versions of the two series say."""
    rate, output = rate.dropna(), output.dropna()
    if max(rate.index[-1], output.index[-1]) >= day:
        raise ValueError(f"{day:%Y-%m-%d}: a number for a month that had not ended")
    # October 2025 was never measured, because of the shutdown: then the month before is used
    before = rate[:rate.index[-1] - pd.DateOffset(years=1)].iloc[-1]
    growth = ((output.iloc[-1] / output.iloc[-2]) ** 4 - 1) * 100
    return {"day": day, "unemployment": rate.iloc[-1],
            "unemployment_change": round(rate.iloc[-1] - before, 1),
            "growth": round(growth, 1)}


def main() -> None:
    old = pd.read_csv(OUTPUT, parse_dates=["day"]) if OUTPUT.exists() else pd.DataFrame(columns=["day"])
    days = [day for day in pd.date_range(FIRST, pd.Timestamp.today(), freq="MS") if day not in set(old["day"])]
    rows = []
    for i in range(0, len(days), BATCH):
        batch = days[i:i + BATCH]
        rate = versions("UNRATE", batch)
        time.sleep(WAIT)
        output = versions("GDPC1", batch)  # real GDP
        time.sleep(WAIT)
        rows += [known(day, rate[day], output[day]) for day in batch]
        print(f"{batch[-1]:%B %Y}", flush=True)
    if rows:
        table = pd.concat([t for t in (old, pd.DataFrame(rows)) if len(t)]).sort_values("day")
        table.to_csv(OUTPUT, index=False, lineterminator="\n")
    print(f"{len(rows)} months added")


if __name__ == "__main__":
    main()
