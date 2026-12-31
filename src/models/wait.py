"""
When will the cutoff pass a priority date?

    python -m src.models.wait            # print how good past answers were
    python -m src.models.wait --write    # and save it in docs/wait-scores.md

The first guess assumes that the cutoff keeps its average speed of the last 10 years, the
best simple method in docs/forecast-scores.md. Then past guesses correct it. For guesses of
about the same length, we look at how the real wait compared: 1 in 10 were shorter than
"low", half were shorter than "middle", and 1 in 10 were longer than "high".

A date is reached in the first month when the cutoff is later than it, or when the category
is Current. The cutoff may still move back after that.

Many past waits have not ended yet. They count as "longer than so far" (Kaplan-Meier), since
leaving them out would make waits look shorter than they are.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.models.bench import HISTORY, RECENT, histories
from src.models.simple import average
from src.pipeline.codes import TABLES
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read

REPORT = Path("docs/wait-scores.md")
GAPS = np.array([15, 30, 61, 91, 137, 182, 274, 365, 548, 730, 1095, 1461, 1826, 2557])  # days behind the cutoff
SPEED_YEARS = 10
LEARN_YEARS = 15  # how far back past guesses are used
LONGEST_GUESS = 120  # months. Longer guesses get no range.
HORIZON = 60  # months. Later than that is only called "later".
SHARES = (0.1, 0.5, 0.9)
ALIKE = 1.5  # a guess of 12 months learns from those of 8 to 18
LEAST = 50  # past guesses that a range needs
CASE = ["table_type", "category", "month", "now", "gap", "guess"]  # countries that share one date count once


def speed(days: np.ndarray) -> float:
    """Days that the cutoff moves in a month."""
    return average(days, 0, 1, SPEED_YEARS)[0] - days[-1]


def guess(gap, days_a_month: float):
    """Months until the cutoff is later than a priority date that is `gap` days after it."""
    return np.floor(np.asarray(gap) / days_a_month) + 1


def replay(df: pd.DataFrame) -> pd.DataFrame:
    """
    A guess in every past month, for priority dates some way behind the cutoff.

    "actual" is the real wait in months, or nan if it had not ended after "seen" months.
    """
    is_current = {key: set(month_number(rows[rows["is_current"]])) for key, rows in df.groupby(SERIES)}
    parts = []
    for key, (first, days) in histories(df).items():
        reached = days.copy()
        reached[[m - first for m in is_current[key]]] = np.inf
        reached[np.isnan(reached)] = -np.inf
        rows = []
        for i in range(HISTORY, len(days) - 1):
            if np.isnan(days[i]) or (pace := speed(days[:i + 1])) <= 0:
                continue
            actual = np.searchsorted(np.maximum.accumulate(reached[i + 1:]), days[i] + GAPS, side="right") + 1.0
            same = np.ones(len(GAPS))
            rows.append(np.column_stack([same * (first + i), same * days[i], GAPS, guess(GAPS, pace), actual,
                                         same * (len(days) - 1 - i)]))
        if rows:
            part = pd.DataFrame(np.concatenate(rows), columns=["month", "now", "gap", "guess", "actual", "seen"])
            parts.append(part.assign(**dict(zip(SERIES, key)), month=part["month"].astype(int),
                                     actual=part["actual"].where(part["actual"] <= part["seen"])))
    return pd.concat(parts, ignore_index=True)


def shares(length: np.ndarray, ended: np.ndarray) -> np.ndarray:
    """The lengths that SHARES of all waits stay within, when some have not ended yet (inf: unknown)."""
    order = np.lexsort((~ended, length))
    length, ended = length[order], ended[order]
    longer = np.cumprod(1 - ended / np.arange(len(length), 0, -1))
    within = [longer <= 1 - share + 1e-12 for share in SHARES]
    return np.array([length[np.argmax(w)] if w.any() else np.inf for w in within])


def ranges(past: pd.DataFrame, now: int) -> np.ndarray:
    """
    For a guess of 1, 2, ... LONGEST_GUESS months: the low, middle and high wait.

    It uses only what was known in the month `now`: earlier guesses, and which waits had ended.
    """
    past = past[(past["month"] < now) & (past["month"] >= now - 12 * LEARN_YEARS)]
    seen = np.minimum(past["seen"], now - past["month"])
    ended = past["actual"] <= seen
    # Compared only by what was known: two countries may have parted since
    past = past.assign(ended=ended, length=past["actual"].where(ended, seen + 1)).drop_duplicates([*CASE, "ended", "length"])
    ended, length, guesses = (past[name].to_numpy() for name in ("ended", "length", "guess"))
    found = np.full((LONGEST_GUESS, len(SHARES)), np.nan)
    for i in range(LONGEST_GUESS):
        alike = (guesses >= (i + 1) / ALIKE) & (guesses <= (i + 1) * ALIKE)
        if alike.sum() >= LEAST:
            found[i] = shares(length[alike] / guesses[alike], ended[alike]) * (i + 1)
    found = np.column_stack([np.floor(found[:, 0]), np.round(found[:, 1]), np.ceil(found[:, 2])])
    # A date further back can't be reached sooner
    return np.maximum.accumulate(np.maximum(found, 1), axis=0)


def check(past: pd.DataFrame, since: int = RECENT) -> pd.DataFrame:
    """Give each fiscal year the ranges known at its start, and see where the real waits fell."""
    parts, last = [], past["month"].max()
    for start in range(since, last + 1, 12):
        rows = past[past["month"].between(start, start + 11) & (past["guess"] <= LONGEST_GUESS)]
        low, middle, high = ranges(past, start)[rows["guess"].astype(int) - 1].T
        parts.append(rows.assign(low=low, middle=middle, high=high))
    rows = pd.concat(parts).dropna(subset=["low"]).drop_duplicates([*CASE, "actual"])
    # Only guesses that we can follow to the end of their range: a fair choice, because it doesn't depend on the wait
    rows = rows[rows["seen"] >= rows["high"].clip(upper=HORIZON)].copy()
    rows["sooner"] = rows["actual"] < rows["low"]
    rows["later"] = (rows["high"] <= HORIZON) & ~(rows["actual"] <= rows["high"])
    rows["inside"] = ~rows["sooner"] & ~rows["later"]
    return rows


def far_reached(past: pd.DataFrame) -> float:
    """How many of the dates whose guess is too long for a range were reached within HORIZON after all."""
    far = past[(past["guess"] > LONGEST_GUESS) & (past["month"] >= RECENT) & (past["seen"] >= HORIZON)]
    far = far.drop_duplicates([*CASE, "actual"])
    return float((far["actual"] <= HORIZON).mean())


def forecast(df: pd.DataFrame, past: pd.DataFrame | None = None) -> dict:
    """What the Predictor page needs. Waits are in months after "made", and None means later than HORIZON."""
    past = replay(df) if past is None else past
    now, checked = int(month_number(df).max()), check(past)
    speeds = {}
    for key, (first, days) in histories(df).items():
        if first + len(days) - 1 != now or len(days) <= HISTORY or np.isnan(days[-1]):
            continue
        window = days[-12 * SPEED_YEARS - 1:]
        start = now - len(window) + 1 + int(np.flatnonzero(~np.isnan(window))[0])
        speeds["-".join(key)] = [round(float(speed(days)), 4), month_name(start)]
    return {
        "made": month_name(now),
        "speeds": speeds,
        "ranges": [[None if not wait <= HORIZON else int(wait) for wait in row] for row in ranges(past, now)],
        "inside": {table: round(float(share), 2) for table, share in checked.groupby("table_type")["inside"].mean().items()},
        "since": month_name(RECENT),
        "far": round(far_reached(past), 2),
    }


def report(df: pd.DataFrame) -> str:
    past = replay(df)
    rows, now = check(past), int(month_number(df).max())
    percent = "{:.0%}".format
    lines = [
        "# How good are the Predictor's ranges?", "",
        f"Made by `python -m src.models.wait --write` from the bulletins up to {month_name(now)}.",
        "Don't edit it by hand.", "",
        "The Predictor says when the cutoff may pass a priority date, as a range. The goal is that the real",
        "month falls inside the range 8 times in 10. This page tests that on the past: each fiscal year since",
        "October 2015 got the ranges that could be made at its start. [wait.py](../src/models/wait.py) explains the method.", "",
        "## Where the real month fell", "",
        "| | Inside | Sooner | Later | Cases |", "|---|---:|---:|---:|---:|",
    ]
    line = lambda name, part: (f"| {name} | {percent(part['inside'].mean())} | {percent(part['sooner'].mean())} | "
                               f"{percent(part['later'].mean())} | {len(part):,} |")
    lines += [line(f"**{name}**", rows[rows["table_type"] == code]) for code, name in TABLES.items()]
    edges = [0, 3, 6, 12, 24, 36, 60, LONGEST_GUESS]
    for low, high in zip(edges, edges[1:]):
        lines.append(line(f"First guess of {low + 1} to {high} months", rows[rows["guess"].between(low + 1, high)]))
    years = (rows["month"] + 3) // 12
    lines += [line(f"Made in fiscal year {year}", rows[years == year]) for year in sorted(years.unique())]
    lines += ["", "\"Later\" is counted only where the range ends within 5 years. Cases overlap a lot, because months",
              "next to each other share the same events. So single years can be far from 8 in 10.", "",
              "## The ranges now", "", "| First guess | 1 in 10 sooner than | Middle | 1 in 10 later than |", "|---|---:|---:|---:|"]
    words = lambda wait: f"{wait:.0f} {'month' if wait == 1 else 'months'}" if wait <= HORIZON else "over 5 years"
    now_ranges = ranges(past, now)
    lines += [f"| {months} months | " + " | ".join(words(wait) for wait in now_ranges[months - 1]) + " |"
              for months in (3, 6, 12, 24, 36, 60, 120)]
    lines += ["", f"A first guess of more than 10 years gets no range. Since October 2015, {percent(far_reached(past))} of those",
              "dates were reached within 5 years after all.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    text = report(read(OUTPUT))
    if "--write" in sys.argv[1:]:
        REPORT.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {REPORT}")
    else:
        print(text)
