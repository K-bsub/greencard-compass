"""
When will the cutoff pass a priority date?

    python -m src.models.wait            # print how good past answers were (half a minute)
    python -m src.models.wait --write    # and save it in docs/wait-scores.md

The first guess comes from the pooled model (pooled.py): how far the cutoff may have moved 1, 3,
6, 12, 24, 36 and 60 months from now, with a straight line in between. Then past guesses correct
it. For guesses of about the same length, we look at how the real wait compared: 1 in 10 were
shorter than "low", half were shorter than "middle", and 1 in 10 were longer than "high". The
same past guesses give the chance of a wait of up to 1, 2 and 5 years.

A date is reached in the first month when the cutoff is later than it, or when the category
is Current. The cutoff may still move back after that.

Many past waits have not ended yet. They count as "longer than so far" (Kaplan-Meier), since
leaving them out would make waits look shorter than they are.

The method was chosen in week 14 and is frozen. tests/test_frozen.py fails if an answer changes.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.models import bench, pooled, risk
from src.models.bench import HORIZONS, RECENT, histories, month_starts
from src.pipeline.codes import TABLES
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read

REPORT = Path("docs/wait-scores.md")
GAPS = np.array([15, 30, 61, 91, 137, 182, 274, 365, 548, 730, 1095, 1461, 1826, 2557, 3653, 5114])  # days: up to 14 years
SPEED_YEARS = 10
LEARN_YEARS = 15  # how far back past guesses are used
LONGEST_GUESS = 120  # months. Longer guesses get no range.
HORIZON = 60  # months. Later than that is only called "later".
SHARES = (0.1, 0.5, 0.9)
WITHIN = (12, 24, 60)  # months: the chance to be reached by then
ALIKE = 1.5  # a guess of 12 months learns from those of 8 to 18
LEAST = 50  # past guesses that a range needs
LEAST_SCORED = 24  # past forecasts that a cutoff needs before we say how far off they were
CASE = ["table_type", "category", "month", "now", "gap", "guess"]  # countries that share one date count once

_MONTHS = np.arange(1, LONGEST_GUESS + 1)
_LINES = np.array([np.where(_MONTHS <= HORIZON, np.interp(_MONTHS, (0, *HORIZONS), (0, *one)), _MONTHS / HORIZON * one[-1])
                   for one in np.eye(len(HORIZONS))])


def paths(moves: pd.DataFrame) -> np.ndarray:
    """For each row of pooled.moves(): the most days that the cutoff has moved after 1, 2, ... LONGEST_GUESS months."""
    # Priority dates are whole days, so rounding up changes no guess
    return np.maximum.accumulate(np.ceil((moves[list(HORIZONS)].to_numpy() @ _LINES).round(6)), axis=1)


def simple_moves(rows: pd.DataFrame) -> pd.DataFrame:
    """The same as pooled.moves(), for the average speed of the last 10 years."""
    speed = rows[f"speed_{SPEED_YEARS}"]
    return rows[[*SERIES, "month", "now"]].join(pd.DataFrame({ahead: ahead * speed for ahead in HORIZONS}))


def guess(gap, path: np.ndarray):
    """Months until the cutoff is later than a priority date `gap` days after it. LONGEST_GUESS + 1: longer."""
    return np.searchsorted(path, gap, side="right") + 1


def replay(df: pd.DataFrame, moves: pd.DataFrame) -> pd.DataFrame:
    """
    A guess for each row of `moves`, for priority dates that are GAPS later than the cutoff.

    Only for dates before the bulletin's month: nobody had a later one yet.
    "actual" is the real wait in months, or nan if it had not ended after "seen" months.
    """
    is_current = {key: set(month_number(rows[rows["is_current"]])) for key, rows in df.groupby(SERIES)}
    series, parts = histories(df), []
    for key, rows in moves.groupby(SERIES):
        first, days = series[key]
        reached = days.copy()
        reached[[m - first for m in is_current[key]]] = np.inf
        reached[np.isnan(reached)] = -np.inf
        found = []
        for month, start, path in zip(rows["month"], month_starts(rows["month"]), paths(rows)):
            i = month - first
            if i == len(days) - 1:
                continue
            gaps = GAPS[days[i] + GAPS < start]
            actual = np.searchsorted(np.maximum.accumulate(reached[i + 1:]), days[i] + gaps, side="right") + 1.0
            same = np.ones(len(gaps))
            found.append(np.column_stack([same * month, same * days[i], gaps, guess(gaps, path), actual,
                                          same * (len(days) - 1 - i)]))
        if found:
            part = pd.DataFrame(np.concatenate(found), columns=["month", "now", "gap", "guess", "actual", "seen"])
            parts.append(part.assign(**dict(zip(SERIES, key)), month=part["month"].astype(int),
                                     actual=part["actual"].where(part["actual"] <= part["seen"])))
    return pd.concat(parts, ignore_index=True)


def longer(length: np.ndarray, ended: np.ndarray) -> tuple:
    """The lengths in order, and after each one the share of waits that are longer. Some have not ended yet."""
    order = np.lexsort((~ended, length))
    length, ended = length[order], ended[order]
    return length, np.cumprod(1 - ended / np.arange(len(length), 0, -1))


def shares(length: np.ndarray, ended: np.ndarray) -> np.ndarray:
    """The lengths that SHARES of all waits stay within (inf: unknown)."""
    length, left = longer(length, ended)
    within = [left <= 1 - share + 1e-12 for share in SHARES]
    return np.array([length[np.argmax(w)] if w.any() else np.inf for w in within])


def learn(past: pd.DataFrame, now: int) -> tuple[np.ndarray, np.ndarray]:
    """
    For a guess of 1, 2, ... LONGEST_GUESS months: the low, middle and high wait, and the chances for WITHIN.

    It uses only what was known in the month `now`: earlier guesses, and which waits had ended.
    """
    past = past[(past["month"] < now) & (past["month"] >= now - 12 * LEARN_YEARS)]
    seen = np.minimum(past["seen"], now - past["month"])
    ended = past["actual"] <= seen
    # Compared only by what was known: two countries may have parted since
    past = past.assign(ended=ended, length=past["actual"].where(ended, seen + 1)).drop_duplicates([*CASE, "ended", "length"])
    ended, length, guesses = (past[name].to_numpy() for name in ("ended", "length", "guess"))
    found = np.full((LONGEST_GUESS, len(SHARES)), np.nan)
    chance = np.full((LONGEST_GUESS, len(WITHIN)), np.nan)
    for i in range(LONGEST_GUESS):
        alike = (guesses >= (i + 1) / ALIKE) & (guesses <= min((i + 1) * ALIKE, LONGEST_GUESS))
        if alike.sum() >= LEAST:
            times = length[alike] / guesses[alike] * (i + 1)
            found[i] = shares(times, ended[alike])
            order, left = longer(times, ended[alike])
            chance[i] = 1 - np.r_[1, left][np.searchsorted(order, np.add(WITHIN, 1e-9))]
    found = np.column_stack([np.floor(found[:, 0]), np.round(found[:, 1]), np.ceil(found[:, 2])])
    # A date further back can't be reached sooner. fmax and fmin skip lengths without a range.
    return (np.where(np.isnan(found), np.nan, np.fmax.accumulate(np.maximum(found, 1), axis=0)),
            np.where(np.isnan(chance), np.nan, np.fmin.accumulate(chance, axis=0)))


def ranges(past: pd.DataFrame, now: int) -> np.ndarray:
    return learn(past, now)[0]


def check(past: pd.DataFrame, since: int = RECENT) -> pd.DataFrame:
    """Give each fiscal year the ranges and chances known at its start, and see where the real waits fell."""
    parts, last = [], past["month"].max()
    for start in range(since, last + 1, 12):
        rows = past[past["month"].between(start, start + 11) & (past["guess"] <= LONGEST_GUESS)]
        found, chance = learn(past, start)
        at = rows["guess"].astype(int) - 1
        low, middle, high = found[at].T
        parts.append(rows.assign(low=low, middle=middle, high=high,
                                 **{f"within_{months}": share for months, share in zip(WITHIN, chance[at].T)}))
    return pd.concat(parts).dropna(subset=["low"]).drop_duplicates([*CASE, "actual"]).reset_index(drop=True)


def judge(checked: pd.DataFrame) -> pd.DataFrame:
    """Where the real month fell: inside the range, sooner or later."""
    # Only guesses that we can follow to the end of their range: a fair choice, because it doesn't depend on the wait
    rows = checked[checked["seen"] >= checked["high"].clip(upper=HORIZON)].copy()
    rows["sooner"] = rows["actual"] < rows["low"]
    rows["later"] = (rows["high"] <= HORIZON) & ~(rows["actual"] <= rows["high"])
    rows["inside"] = ~rows["sooner"] & ~rows["later"]
    return rows


def hopeful(checked: pd.DataFrame, months: int = HORIZON) -> list[float]:
    """Of the chances between 25% and 90% for the longest time: the average, and how often it came true."""
    given = checked.loc[checked["seen"] >= months, f"within_{months}"]
    given = given[given.between(0.25, 0.9)]
    return [round(float(given.mean()), 2), round(float((checked.loc[given.index, "actual"] <= months).mean()), 2)]


def far_reached(past: pd.DataFrame) -> float:
    """How many of the dates whose guess is too long for a range were reached within HORIZON after all."""
    far = past[(past["guess"] > LONGEST_GUESS) & (past["month"] >= RECENT) & (past["seen"] >= HORIZON)]
    far = far.drop_duplicates([*CASE, "actual"])
    return float((far["actual"] <= HORIZON).mean())


def days_off(rows: pd.DataFrame, moves: pd.DataFrame, ahead: int = 12) -> pd.Series:
    """For each series: how far off the pooled model was one year ahead since RECENT, in days on average."""
    moves = moves[moves["month"] >= RECENT]
    off = (moves["now"] + moves[ahead] - rows.loc[moves.index, f"after_{ahead}"]).abs().dropna()
    found = off.groupby([moves[name] for name in SERIES]).agg(["mean", "size"])
    return found.loc[found["size"] >= LEAST_SCORED, "mean"]


def forecast(df: pd.DataFrame) -> dict:
    """What the Predictor page needs. Waits are in months after "made", and None means later than HORIZON."""
    rows = pooled.examples(df)
    moves = pooled.moves(rows)
    past, now = replay(df, moves), int(month_number(df).max())
    checked = check(past)
    inside = judge(checked).groupby("table_type")["inside"].mean()
    found, chance = learn(past, now)
    latest, series = moves[moves["month"] == now], histories(df)
    speeds = rows.loc[latest.index, f"speed_{SPEED_YEARS}"]
    cutoffs = {}
    for key, path, speed in zip(latest[SERIES].itertuples(index=False, name=None), paths(latest), speeds):
        first, days = series[key]
        window = days[-12 * SPEED_YEARS - 1:]
        start = now - len(window) + 1 + int(np.flatnonzero(~np.isnan(window))[0])
        cutoffs["-".join(key)] = {"path": path.astype(int).tolist(), "speed": [round(float(speed), 4), month_name(start)]}
    for key, off in days_off(rows, moves).items():
        if "-".join(key) in cutoffs:
            cutoffs["-".join(key)]["off"] = round(off)
    return {
        "made": month_name(now),
        "cutoffs": cutoffs,
        "ranges": [[None if not wait <= HORIZON else int(wait) for wait in row] for row in found],
        "chances": [[round(float(share), 2) for share in row] for row in chance],
        "back": {name: round(float(share), 2) for name, share in risk.latest(rows, df).items()},
        "inside": {table: round(float(share), 2) for table, share in inside.items()},
        "hopeful": hopeful(checked),
        "since": month_name(RECENT),
        "far": round(far_reached(past), 2),
    }


def _percent(share: float) -> str:
    return f"{share:.0%}"


def _versus(new: pd.DataFrame, old: pd.DataFrame) -> list[str]:
    """The new ranges against those from the average speed, for the same priority dates."""
    both = new.merge(old, on=[*SERIES, "month", "gap"], suffixes=("_new", "_old"))
    end, scores, table = HORIZON + 1, both[["month"]].assign(ahead=0), []
    for name, tag in (("Average speed, 10 years", "old"), ("Pooled model", "new")):
        low, middle, high = (both[f"{column}_{tag}"].clip(upper=end) for column in ("low", "middle", "high"))
        real = both[f"actual_{tag}"].fillna(end).clip(upper=end)
        scores[name] = high - low + 10 * (low - real).clip(lower=0) + 10 * (real - high).clip(lower=0)
        table.append([name, _percent(both[f"inside_{tag}"].mean()), f"{(high - low).mean():.0f} months",
                      f"{(middle - real).abs().mean():.1f} months", f"{scores[name].mean():.0f}"])
    ratio = bench.compare(scores, "Pooled model", 0, "Average speed, 10 years")
    return ["## Against the simple method", "",
            f"The same {len(both):,} cases, with the first guess from each method. \"Over 5 years\" counts as {end} months.",
            "The score adds the width of the range and 10 times the months by which it missed. Lower is better.", "",
            *bench._markdown(["First guess from", "Inside", "Width", "Middle off by", "Score"], table),
            "The score of the pooled model is {:.2f} times that of the simple method ({:.2f} to {:.2f}). If the range".format(*ratio),
            "includes 1, the difference could be luck.", ""]


def _chances(checked: pd.DataFrame) -> list[str]:
    edges, table = [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.01], []
    for low, high in zip(edges, edges[1:]):
        row = [f"{low:.0%} to {min(high, 1):.0%}"]
        for months in WITHIN:
            part = checked[(checked["seen"] >= months) & checked[f"within_{months}"].between(low, high, inclusive="left")]
            row += [f"{part[f'within_{months}'].mean():.0%}, {(part['actual'] <= months).mean():.0%} ({len(part):,})"
                    if len(part) >= 100 else "too few"]
        table.append(row)
    return ["## Were the chances right?", "",
            "The average chance that was given, how often the date was really reached by then, and the number of cases.", "",
            *bench._markdown(["Chance given", "Within 1 year", "Within 2 years", "Within 5 years"], table)]


def report(df: pd.DataFrame) -> str:
    examples = pooled.examples(df)
    moves = pooled.moves(examples)
    past, now = replay(df, moves), int(month_number(df).max())
    checked = check(past)
    rows = judge(checked)
    simple = simple_moves(examples).loc[moves.index]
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
    line = lambda name, part: (f"| {name} | {_percent(part['inside'].mean())} | {_percent(part['sooner'].mean())} | "
                               f"{_percent(part['later'].mean())} | {len(part):,} |")
    lines += [line("**Both tables**", rows)]
    lines += [line(f"**{name}**", rows[rows["table_type"] == code]) for code, name in TABLES.items()]
    edges = [0, 3, 6, 12, 24, 36, 60, LONGEST_GUESS]
    for low, high in zip(edges, edges[1:]):
        lines.append(line(f"First guess of {low + 1} to {high} months", rows[rows["guess"].between(low + 1, high)]))
    years = (rows["month"] + 3) // 12
    lines += [line(f"Made in fiscal year {year}", rows[years == year]) for year in sorted(years.unique())]
    lines += ["", "\"Later\" is counted only where the range ends within 5 years. Cases overlap a lot, because months",
              "next to each other share the same events. So single years can be far from 8 in 10.", "",
              *_versus(rows, judge(check(replay(df, simple)))), *_chances(checked),
              "## The ranges now", "", "| First guess | 1 in 10 sooner than | Middle | 1 in 10 later than |", "|---|---:|---:|---:|"]
    words = lambda wait: f"{wait:.0f} {'month' if wait == 1 else 'months'}" if wait <= HORIZON else "over 5 years"
    now_ranges = ranges(past, now)
    lines += [f"| {months} months | " + " | ".join(words(wait) for wait in now_ranges[months - 1]) + " |"
              for months in (3, 6, 12, 24, 36, 60, 120)]
    lines += ["", f"A first guess of more than 10 years gets no range. Since October 2015, {_percent(far_reached(past))} of those",
              "dates were reached within 5 years after all.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    text = report(read(OUTPUT))
    if "--write" in sys.argv[1:]:
        REPORT.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {REPORT}")
    else:
        print(text)
