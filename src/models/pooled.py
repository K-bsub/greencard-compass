"""
One model for all series: how fast will the cutoff move?

    python -m src.models.pooled            # print the scores (about a minute)
    python -m src.models.pooled --write    # and save them in docs/model-scores.md

The simple methods look at one series at a time. This one learns from all of them together
what usually follows a certain kind of past: a fast year, a long stop, a fall. It is a set of
small decision trees (gradient boosting). It starts from the average speed of the last 10
years and learns by how much to correct it. There is one model for each number of months ahead.

What it knows about each cutoff (PAST), from the bulletins only:
- speed_1, speed_3, speed_10: days a month, on average over the last years.
- move_1, move_6: days a month over the last month and the last 6 months.
- below: days under the highest cutoff of the last 5 years. It is above 0 after a fall.
- still: months since the cutoff last moved.
- back: the share of the last 36 bulletins in which the cutoff moved backward.
- age: days from the cutoff to the bulletin.
- fiscal_month: 0 is October, when a new year's visas start.
- employment, filing: 1 for employment categories, and for the Dates for Filing table.

variables.py has more: people waiting, visa limits, the economy and politics. The report
tries each group of them.

To be fair to the past, a forecast of one fiscal year only learns from what had already
happened when that year began.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, cpu_count, delayed, parallel_config
from sklearn.ensemble import HistGradientBoostingRegressor

from src.models import bench, risk
from src.models.bench import HISTORY, HORIZONS, RECENT, histories, month_starts
from src.models.variables import DEMAND, ECONOMY, POLITICS, VARIABLES, load, variables
from src.pipeline.codes import EMPLOYMENT
from src.pipeline.load_bulletins import SERIES, month_name, month_number

REPORT = Path("docs/model-scores.md")
PAST = ["speed_1", "speed_3", "speed_10", "move_1", "move_6", "below", "still", "back", "age", "fiscal_month",
        "employment", "filing"]
GROUPS = {"People waiting, visa limits, gap": DEMAND, "Economy": ECONOMY, "Politics": POLITICS, "All of them": VARIABLES}
SINCE = 2000 * 12 + 9  # October 2000: the first year with enough earlier years to learn from
LEAST = 300  # past examples that a model needs
SAME = ["table_type", "category", "month", "now"]  # countries that share one date count once
SIMPLE = "Average speed, 10 years"  # the best simple method
WORKERS = min(8, cpu_count())
TREES = dict(max_iter=120, learning_rate=0.05, max_leaf_nodes=8, l2_regularization=10, random_state=0)


def _speed(days: np.ndarray, years: int) -> np.ndarray:
    """What simple.average() uses, for every month at once."""
    at = np.arange(len(days))
    known = np.where(np.isnan(days), len(days), at)
    next_known = np.minimum.accumulate(known[::-1])[::-1]
    start = next_known[np.maximum(at - 12 * years, 0)]
    months = at - start
    return np.where(months > 0, (days - days[np.minimum(start, len(days) - 1)]) / np.maximum(months, 1), 0.0)


def examples(df: pd.DataFrame) -> pd.DataFrame:
    """One row for each cutoff with 3 years behind it: PAST, and the cutoffs that came later ("after_12")."""
    parts = []
    for (table, category, country), (first, days) in histories(df).items():
        line, at = pd.Series(days), np.arange(len(days))
        months, moves, filled = first + at, line.diff(), line.ffill()
        part = pd.DataFrame({
            "table_type": table, "category": category, "chargeability": country, "month": months, "now": days,
            **{f"speed_{years}": _speed(days, years) for years in (1, 3, 10)},
            **{f"move_{n}": line.diff(n) / n for n in (1, 6)},
            "below": line.rolling(61, min_periods=1).max() - line,
            "still": at - pd.Series(at).where(filled.ne(filled.shift())).ffill(),
            "back": moves.lt(0).where(moves.notna()).astype(float).rolling(36, min_periods=1).mean(),
            "age": month_starts(months) - days,
            "fiscal_month": (months + 3) % 12,
            "employment": float(category in EMPLOYMENT), "filing": float(table == "DFF"),
            **{f"after_{ahead}": line.shift(-ahead) for ahead in HORIZONS},
        })
        parts.append(part[(at >= HISTORY) & ~np.isnan(days)])
    rows = pd.concat(parts, ignore_index=True)
    rows["weight"] = 1 / rows.groupby(SAME)["month"].transform("size")
    return rows


def fit(rows: pd.DataFrame, ahead: int, now: int, names: list = PAST) -> HistGradientBoostingRegressor | None:
    """Learn from the forecasts that had come true by the month `now`."""
    past = rows[(rows["month"] + ahead <= now) & rows[f"after_{ahead}"].notna()]
    if len(past) < LEAST:
        return None
    correction = (past[f"after_{ahead}"] - past["now"]) / ahead - past["speed_10"]
    # Absolute errors: a few jumps of many years must not decide everything
    model = HistGradientBoostingRegressor(loss="absolute_error", min_samples_leaf=min(150, len(past) // 8), **TREES)
    return model.fit(past[names], correction, sample_weight=past["weight"])


def predict(model, rows: pd.DataFrame, ahead: int, names: list = PAST) -> np.ndarray:
    """The cutoff in days, `ahead` months later. It can't be later than its own bulletin."""
    cutoff = rows["now"] + ahead * (rows["speed_10"] + model.predict(rows[names]))
    return np.minimum(cutoff, month_starts(rows["month"] + ahead))


def walk(rows: pd.DataFrame, ahead: int, names: list = PAST, since: int = SINCE) -> pd.Series:
    """A forecast for every row since then. The model is made again at the start of each fiscal year."""
    found = pd.Series(np.nan, index=rows.index)
    for start in range(since, int(rows["month"].max()) + 1, 12):
        year = rows["month"].between(start, start + 11)
        if year.any() and (model := fit(rows, ahead, start, names)):
            found[year] = predict(model, rows[year], ahead, names)
    return found


def _together(jobs) -> list:
    # One thread each. More threads wait for each other, and are far slower on a busy computer.
    with parallel_config("loky", n_jobs=WORKERS, inner_max_num_threads=1):
        return Parallel()(jobs)


def moves(rows: pd.DataFrame, since: int = SINCE) -> pd.DataFrame:
    """For every row since then: the days that the cutoff is expected to move in 1, 3, ... 60 months."""
    found = _together(delayed(walk)(rows, ahead, since=since) for ahead in HORIZONS)
    moved = pd.concat(found, axis=1, keys=HORIZONS).sub(rows["now"], axis=0)
    return rows[[*SERIES, "month", "now"]].join(moved).dropna(subset=list(HORIZONS))


def forecasts(rows: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """In the form that bench.py scores: the pooled model, each group of variables, and two simple methods."""
    runs = {"Pooled model": (PAST, SINCE)} | {name: (PAST + more, RECENT) for name, more in GROUPS.items()}
    jobs = [(name, ahead) for ahead in horizons for name in runs]
    done = dict(zip(jobs, _together(delayed(walk)(rows, ahead, *runs[name]) for name, ahead in jobs)))
    parts = []
    for ahead in horizons:
        limit = month_starts(rows["month"] + ahead)
        parts.append(rows[[*SERIES, "month", "now"]].assign(
            ahead=ahead, actual=rows[f"after_{ahead}"],
            **{bench.BASE: np.minimum(rows["now"], limit), SIMPLE: np.minimum(rows["now"] + ahead * rows["speed_10"], limit)},
            **{name: done[name, ahead] for name in runs}))
    return pd.concat(parts, ignore_index=True).dropna(subset="Pooled model")


def report(sources: dict) -> str:
    """The scores as a page for docs/."""
    df = sources["bulletins"]
    rows = examples(df).merge(variables(sources), on=[*SERIES, "month"], how="left")
    found, horizons = forecasts(rows), HORIZONS
    header, ratio = ["", *map(bench._ahead, horizons)], "{:.2f} ({:.2f} to {:.2f})".format
    main = [bench.BASE, SIMPLE, "Pooled model"]
    lines = [
        "# Does a richer model do better?", "",
        f"Made by `python -m src.models.pooled --write` from the bulletins up to {month_name(month_number(df).max())}.",
        "Don't edit it by hand.", "",
        "The pooled model learns from all series together. [pooled.py](../src/models/pooled.py) explains it. The rules are",
        "those of [forecast-scores.md](forecast-scores.md). Each fiscal year is forecast by a model that only learned",
        "from what had happened when that year began.", "",
    ]
    for title, off in bench.periods(bench.errors(found, main)).items():
        lines += [f"## {title}", ""]
        for measure, words in (("mean", "Average days off"), ("median", "Middle value of the days off")):
            scores = bench.score(off, main, measure)
            best = scores.round().min()
            lines += [f"**{words}** (the best in bold)", "", *bench._markdown(header, [
                [name, *(f"**{v:,.0f}**" if round(v) == best[h] else f"{v:,.0f}" for h, v in row.items())]
                for name, row in scores.iterrows()])]
        lines += ["**Average days off of the pooled model, divided by those of a simple method.** Below 1 is better. If the",
                  "range includes 1, the difference could be luck.", "",
                  *bench._markdown(header, [[f"Against {base[0].lower() + base[1:]}",
                                             *(ratio(*bench.compare(off, "Pooled model", h, base)) for h in horizons)]
                                            for base in main[:2]])]
    off = bench.errors(found[found["month"] >= RECENT], ["Pooled model", *GROUPS])
    lines += ["## Do the other variables help?", "",
              "Each group was added to the pooled model. The numbers are its average days off, divided by those of the pooled",
              "model without it, since October 2015.", "",
              *bench._markdown(header, [[name, *(ratio(*bench.compare(off, name, h, "Pooled model")) for h in horizons)]
                                        for name in GROUPS])]
    return "\n".join(lines + risk.report(rows, df, PAST))


if __name__ == "__main__":
    text = report(load())
    if "--write" in sys.argv[1:]:
        REPORT.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {REPORT}")
    else:
        print(text)
