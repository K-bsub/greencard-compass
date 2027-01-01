"""
Write the website's data, site/data, from data/processed/bulletin_timeseries.csv.

    python -m src.pipeline.export_site

- index.json: the latest month, the names of the tables, categories and countries, and
  the first and last month of every series. "now" has the value of the latest month and of
  the month before, and "filing" the table that USCIS accepts in the latest month.
- series/FAD-EB2-IND.json: one series. "values" has one entry for every month from
  "first": a date, "C" (Current), "U" (Unavailable), or null if the bulletin had no such row.
- forecast.json: what the Predictor needs to look up an answer, from src/models/wait.py.
  "path" says how many days each cutoff may have moved after 1, 2, ... 120 months. That gives
  the first guess, and "ranges" and "chances" have one row for each length of guess.

The files are not committed. GitHub makes them again each time it publishes the site.
"""

import json
import shutil
from pathlib import Path

import pandas as pd

from src.models.wait import forecast
from src.pipeline.codes import CATEGORIES, COUNTRIES, EMPLOYMENT, TABLES
from src.pipeline.filing_charts import read_charts
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read

FOLDER = Path("site/data")


def series_values(series: pd.DataFrame) -> tuple[int, list]:
    """The first month of one series, and its value in every month from then to its last."""
    shown = series["priority_date"].dt.strftime("%Y-%m-%d")
    shown = shown.mask(series["is_current"], "C").mask(series["is_unavailable"], "U")
    by_month = dict(zip(month_number(series), shown))
    first, last = min(by_month), max(by_month)
    return first, [by_month.get(month) for month in range(first, last + 1)]


def export(df: pd.DataFrame, folder: Path = FOLDER, charts: dict | None = None) -> int:
    """Write the files. charts: what filing_charts.py saved. Returns how many series there are."""
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "series").mkdir(parents=True)
    latest = month_number(df).max()
    spans, now = {}, {}
    for key, series in df.groupby(SERIES):
        name = "-".join(key)
        first, values = series_values(series)
        spans[name] = [month_name(first), month_name(first + len(values) - 1)]
        if first + len(values) - 1 == latest:
            now[name] = [values[-1], values[-2] if len(values) > 1 else None]
        _write(folder / "series" / f"{name}.json", {"first": month_name(first), "values": values})
    starts = month_number(df).groupby(df["table_type"]).min()
    _write(folder / "index.json", {
        "latest": month_name(latest),
        "filing": (charts or {}).get(month_name(latest), {}),
        "tables": {code: {"name": name, "first": month_name(starts[code])} for code, name in TABLES.items()},
        "categories": {code: {"name": name, "kind": "employment" if code in EMPLOYMENT else "family"}
                       for code, name in CATEGORIES.items()},
        "countries": COUNTRIES,
        "series": spans,
        "now": now,
    })
    _write(folder / "forecast.json", forecast(df))
    return len(spans)


def _write(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, separators=(",", ":"), allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    print(f"{export(read(OUTPUT), charts=read_charts())} series written to {FOLDER}")
