"""
How good are the forecasts that the Predictor really gave?

    python -m src.models.scorecard            # print it
    python -m src.models.scorecard --write    # and save it in docs/scorecard.md

The other reports replay the past. This one only uses data/forecasts/, which save_forecast.py
writes before anybody knows what comes next. The daily update makes it again with each bulletin.

A range can take years to come true. To be fair from the start, each part of it is checked only
when its time is over: for every wait whose "low" month has passed, was it really longer? If we
only looked at waits that have ended, the short ones would come first and look typical.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.models.bench import _ahead, _markdown, histories, month_starts
from src.models.wait import CASE, GAPS, guess
from src.pipeline.codes import CATEGORIES, COUNTRIES, TABLES
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read
from src.pipeline.save_forecast import FOLDER

REPORT = Path("docs/scorecard.md")
AHEAD = (1, 2, 3, 6, 12, 24, 36, 60)  # months that get a row of their own
_EPOCH = pd.Timestamp("1970-01-01")


def saved(folder: Path = FOLDER) -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


def _number(month: str) -> int:
    year, number = map(int, month.split("-"))
    return year * 12 + number - 1


def _values(df: pd.DataFrame) -> dict:
    """For each series: its first month, and days for a date, inf for Current, -inf for Unavailable, nan for no row."""
    found = {}
    marks = df.assign(month=month_number(df)).groupby(SERIES)
    for key, (first, days) in histories(df).items():
        rows, values = marks.get_group(key), days.copy()
        values[(rows.loc[rows["is_current"], "month"] - first).to_numpy()] = np.inf
        values[(rows.loc[rows["is_unavailable"], "month"] - first).to_numpy()] = -np.inf
        found[key] = first, values
    return found


def _each(df: pd.DataFrame, forecasts: list[dict]):
    """Each forecast of each cutoff, with the bulletins that came after it."""
    values = _values(df)
    for forecast in forecasts:
        made = _number(forecast["made"])
        for name, about in forecast["cutoffs"].items():
            key = tuple(name.split("-"))
            first, days = values[key]
            now = float((pd.Timestamp(forecast["now"][name]) - _EPOCH).days)
            yield forecast, made, key, about, now, days[made - first + 1:]


def moves(df: pd.DataFrame, forecasts: list[dict]) -> pd.DataFrame:
    """Where each cutoff was expected, and where it was. Countries that share one date count once."""
    rows = []
    for _, made, key, about, now, later in _each(df, forecasts):
        for ahead, actual in enumerate(later[:len(about["path"])], 1):
            if np.isfinite(actual):
                expected = min(now + about["path"][ahead - 1], month_starts([made + ahead])[0])
                rows.append([*key, made, ahead, now, expected, actual])
    found = pd.DataFrame(rows, columns=[*SERIES, "made", "ahead", "now", "expected", "actual"])
    found = found.sort_values("chargeability", key=lambda country: country != "ROW", kind="stable")  # the name that stays
    return found.drop_duplicates(["table_type", "category", "made", "ahead", "now", "actual"]).assign(
        off=lambda d: (d["expected"] - d["actual"]).abs(), still=lambda d: (d["now"] - d["actual"]).abs())


def waits(df: pd.DataFrame, forecasts: list[dict]) -> pd.DataFrame:
    """
    The range for priority dates that are GAPS later than the cutoff, and the real wait.

    low, middle, high: months, inf for more than 5 years. actual: inf if it had not ended after "seen" months.
    """
    rows = []
    for forecast, made, key, about, now, later in _each(df, forecasts):
        reached = np.maximum.accumulate(np.where(np.isnan(later), -np.inf, later))
        for gap in GAPS[now + GAPS < month_starts([made])[0]]:
            first_guess = int(guess(gap, np.array(about["path"])))
            if first_guess <= len(forecast["ranges"]):
                wait = np.searchsorted(reached, now + gap, side="right") + 1
                rows.append([*key, made, now, gap, first_guess, *(np.inf if v is None else v for v in forecast["ranges"][first_guess - 1]),
                             wait if wait <= len(later) else np.inf, len(later)])
    found = pd.DataFrame(rows, columns=[*SERIES, "month", "now", "gap", "guess", "low", "middle", "high", "actual", "seen"])
    return found.drop_duplicates([*CASE, "actual"])


def backs(df: pd.DataFrame, forecasts: list[dict]) -> pd.DataFrame:
    """The chance that was given for a move back within 12 months, and if it happened. Only after those months."""
    rows = [[*key, made, now, forecast["back"]["-".join(key[:2])], bool((later[:12] < now).any())]
            for forecast, made, key, _, now, later in _each(df, forecasts) if len(later) >= 12]
    return pd.DataFrame(rows, columns=[*SERIES, "made", "now", "chance", "moved"]).drop_duplicates(
        ["table_type", "category", "made", "now", "moved"])


def _checks(found: pd.DataFrame) -> list[list[str]]:
    table = []
    for name, words, goal in (("low", "Ended before the range", "10%"), ("middle", "Ended by the middle month", "50%"),
                              ("high", "Ended by the end of the range", "90%")):
        limit = found[name] - (name == "low")
        due = found[(limit >= 1) & (limit <= found["seen"])]
        share = f"{(due['actual'] <= limit[due.index]).mean():.0%}" if len(due) else "not known yet"
        table.append([words, goal, share, str(due["month"].nunique()), f"{len(due):,}"])
    return table


def _last(found: pd.DataFrame) -> pd.DataFrame:
    """The forecasts of the month before, for the latest bulletin."""
    return found[(found["ahead"] == 1) & (found["made"] == found["made"][found["ahead"] == 1].max())]


def summary(df: pd.DataFrame, forecasts: list[dict]) -> str:
    """One sentence about the latest bulletin, for the monthly issue. Empty if it was not forecast."""
    last = _last(moves(df, forecasts))
    if last.empty or last["made"].iloc[0] + 1 != month_number(df).max():
        return ""
    return (f"Last month's forecasts for all cutoffs were off by {last['off'].mean():,.1f} days on average. "
            f"Assuming no change would have been off by {last['still'].mean():,.1f} days.")


def report(df: pd.DataFrame, forecasts: list[dict]) -> str:
    found, latest = moves(df, forecasts), int(month_number(df).max())
    lines = ["# How good are the real forecasts?", "",
             "The daily update makes this page with `python -m src.models.scorecard --write`. Don't edit it by hand.", "",
             f"It compares the [saved forecasts](../data/forecasts) with the bulletins that came later, up to {month_name(latest)}.",
             "Nobody knew those bulletins when the forecasts were made, so this is a fairer test than the",
             "[replays of the past](wait-scores.md). [scorecard.py](../src/models/scorecard.py) explains it.", ""]
    if found.empty:
        return "\n".join([*lines, f"**There is no result yet.** The first forecasts are from {forecasts[0]['made']}, and no later bulletin has come.", ""])

    shown = [ahead for ahead in AHEAD if (found["ahead"] == ahead).any()]
    rows = []
    for ahead in shown:
        part = found[found["ahead"] == ahead]
        rows.append([_ahead(ahead), f"{part['off'].mean():,.0f} days", f"{part['still'].mean():,.0f} days",
                     str(part["made"].nunique()), f"{len(part):,}"])
    lines += ["## Where the cutoffs would be", "", "How far off the forecasts were on average, and how far off it would have been to assume no change.", "",
              *_markdown(["Months ahead", "Forecast", "No change", "Forecasts from", "Cutoffs"], rows),
              "\"Forecasts from\" is the number of months whose forecasts could be compared. With fewer than 12, one unusual month",
              "can decide the result.", "",
              "In most months a cutoff doesn't move, so \"no change\" is hard to beat for the first few months. The forecasts are",
              "made for longer waits.", ""]

    last = _last(found).nlargest(5, "off")
    date = lambda days: (_EPOCH + pd.Timedelta(days, "D")).strftime("%Y-%m-%d")
    lines += [f"## The largest mistakes for {month_name(int(last['made'].iloc[0]) + 1)}", "",
              *_markdown(["Cutoff", "Before", "Forecast", "Real", "Days off"],
                         [[f"{TABLES[r.table_type]}, {CATEGORIES[r.category]}, {COUNTRIES[r.chargeability]}",
                           date(r.now), date(r.expected), date(r.actual), f"{r.off:,.0f}"] for r in last.itertuples()])]

    lines += ["## The ranges", "", "For priority dates from 15 days to 14 years after each cutoff. Each part of a range is checked when its time is over.", "",
              *_markdown(["", "Goal", "Real", "Forecasts from", "Cases"], _checks(waits(df, forecasts))),
              "Cases overlap a lot, because they share the same events. In the first year, one busy or quiet month can decide the result.", "", "## Moving back within a year", ""]
    moved = backs(df, forecasts)
    lines += ([f"We gave a chance of {moved['chance'].mean():.0%} on average, and it happened for {moved['moved'].mean():.0%} of "
               f"{len(moved):,} cutoffs.", ""] if len(moved)
              else ["Not known yet. The first result comes 12 months after the first forecast.", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    text = report(read(OUTPUT), saved())
    if "--write" in sys.argv[1:]:
        REPORT.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {REPORT}")
    else:
        print(text)
