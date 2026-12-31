"""
The test bench: how far off would each method have been in the past?

    python -m src.models.bench            # print the scores
    python -m src.models.bench --write    # and save them in docs/forecast-scores.md

It goes back to every past month, gives a method the bulletins up to that month and no
later ones, and compares its forecast with the bulletin that came 1 to 60 months later.

The rules:
- A forecast is made where the bulletin has a date and the series has 3 years behind it.
- It is scored where the later bulletin has a date too. "no_date" says how often it had none.
- Countries that share one date count once, because the bulletin moves them together.
- A forecast can't be later than the bulletin's own month. No cutoff can.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.models.simple import METHODS
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read

HORIZONS = (1, 3, 6, 12, 24, 36, 60)
HISTORY = 36  # months a series must have before its first forecast
RECENT = 2015 * 12 + 9  # October 2015: when Dates for Filing began
REPORT = Path("docs/forecast-scores.md")
BASE = "No change"

_EPOCH = pd.Timestamp("1970-01-01")


def month_starts(months) -> np.ndarray:
    """The first day of each month, in days."""
    months = np.asarray(months)
    return np.array([f"{m // 12:04}-{m % 12 + 1:02}-01" for m in months], "datetime64[D]").astype(float)


def histories(df: pd.DataFrame) -> dict:
    """For each series: its first month, and one value per month in days (nan: no date)."""
    days = (df["priority_date"] - _EPOCH).dt.days.astype(float)
    table = df[SERIES].assign(month=month_number(df), days=days)
    found = {}
    for key, series in table.groupby(SERIES):
        series = series.set_index("month")["days"]
        found[key] = series.index.min(), series.reindex(range(series.index.min(), series.index.max() + 1)).to_numpy()
    return found


def replay(df: pd.DataFrame, methods: dict = METHODS, horizons=HORIZONS) -> pd.DataFrame:
    """One row for each forecast and its true value. "actual" is nan where there was no date."""
    horizons, parts = np.array(horizons), []
    for key, (first, days) in histories(df).items():
        for i in range(HISTORY, len(days) - 1):
            if np.isnan(days[i]):
                continue
            steps = horizons[i + horizons < len(days)]
            if not len(steps):
                continue
            month = first + i
            limit = month_starts(month + steps)
            part = {**dict(zip(SERIES, key)), "month": month, "ahead": steps, "now": days[i], "actual": days[i + steps]}
            for name, method in methods.items():
                part[name] = np.minimum(method(days[:i + 1].copy(), month, steps[-1])[steps - 1], limit)
            parts.append(pd.DataFrame(part))
    return pd.concat(parts, ignore_index=True)


def errors(forecasts: pd.DataFrame, methods=METHODS) -> pd.DataFrame:
    """Days off for each method, with the countries that share a date as one row."""
    dated = forecasts.dropna(subset="actual")
    off = dated[["table_type", "category", "month", "ahead", "now", "actual"]].copy()
    for name in methods:
        off[name] = (dated[name] - dated["actual"]).abs()
    return off.groupby(["table_type", "category", "month", "ahead", "now", "actual"], as_index=False).mean()


def score(off: pd.DataFrame, methods=METHODS, measure="mean") -> pd.DataFrame:
    """The mean or median days off: one row for each method, one column for each horizon."""
    return off.groupby("ahead")[list(methods)].agg(measure).T


def compare(off: pd.DataFrame, name: str, ahead: int, base: str = BASE, draws: int = 2000) -> tuple:
    """
    The mean error of a method divided by that of another, and its 90% range.

    Months next to each other share the same events, so whole fiscal years are drawn again,
    not single forecasts.
    """
    rows = off[off["ahead"] == ahead]
    years = rows.groupby((rows["month"] + 3) // 12)[[name, base]].sum().to_numpy()
    drawn = years[np.random.default_rng(0).integers(len(years), size=(draws, len(years)))].sum(axis=1)
    ratio = years.sum(axis=0)
    return ratio[0] / ratio[1], *np.quantile(drawn[:, 0] / drawn[:, 1], [0.05, 0.95])


def periods(off: pd.DataFrame) -> dict:
    """A forecast belongs to the earlier period only if it also ended there."""
    return {"Until September 2015": off[off["month"] + off["ahead"] < RECENT],
            "Since October 2015": off[off["month"] >= RECENT]}


def _ahead(months: int) -> str:
    return f"{months} month{'s' * (months > 1)}" if months < 12 else f"{months // 12} year{'s' * (months > 12)}"


def _markdown(header: list, rows: list) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|---|" + "---:|" * (len(header) - 1),
            *("| " + " | ".join(row) + " |" for row in rows), ""]


def report(df: pd.DataFrame, methods: dict = METHODS, horizons=HORIZONS) -> str:
    """The scores as a page for docs/."""
    forecasts = replay(df, methods, horizons)
    header = ["Method", *map(_ahead, horizons)]
    no_date = forecasts["actual"].isna().groupby(forecasts["ahead"]).mean()
    lines = [
        "# How far off are simple forecasts?", "",
        f"Made by `python -m src.models.bench --write` from the bulletins up to {month_name(month_number(df).max())}.",
        "Don't edit it by hand.", "",
        "For every past month, each method got the bulletins up to that month and no later ones. Its forecasts",
        "were then compared with the bulletins that followed. The methods are in "
        "[simple.py](../src/models/simple.py).", "",
        "- A forecast needs a series with 3 years behind it and a date in its latest bulletin.",
        "- Countries that share one date count once.",
        "- A forecast can't be later than the bulletin's own month, because no cutoff can.",
        "- A forecast is in the earlier period only if it also ended there.", "",
        "The scores leave out later bulletins that were Current or Unavailable, because they have no date to",
        "compare with. This is how many there were:", "",
        *_markdown(["", *map(_ahead, horizons)], [["No date later on", *(f"{no_date[h]:.0%}" for h in horizons)]]),
    ]
    for title, off in periods(errors(forecasts, methods)).items():
        lines += [f"## {title}", ""]
        for measure, words in (("mean", "Average days off"), ("median", "Middle value of the days off")):
            scores = score(off, methods, measure)
            best = scores.round().min()
            lines += [f"**{words}** (the best in bold)", "", *_markdown(header, [
                [name, *(f"**{v:,.0f}**" if round(v) == best[h] else f"{v:,.0f}" for h, v in row.items())]
                for name, row in scores.iterrows()])]
        lines += ["**Average days off, divided by those of no change.** Below 1 is better than no change. The range",
                  "shows how much it could be luck: if it includes 1, the difference is not certain.", "",
                  *_markdown(header, [[name, *("{:.2f} ({:.2f} to {:.2f})".format(*compare(off, name, h)) for h in horizons)]
                                      for name in methods if name != BASE])]
    lines += ["The ranges draw whole fiscal years again and again, because months next to each other share the same",
              "events. For 3 and 5 years ahead they are still too narrow, because those forecasts overlap for longer.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    text = report(read(OUTPUT))
    if "--write" in sys.argv[1:]:
        REPORT.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {REPORT}")
    else:
        print(text)
