"""
How likely is a cutoff to move backward within a year?

"Backward" means that one of the next 12 bulletins has an earlier date than now, or no visas at
all (Unavailable). Four ways to give the chance, all from what was known at the time:

- Every cutoff the same: how often it happened in the last 15 years.
- By table and kind: the same, for employment or family in one table.
- By table and category: the same, for one category.
- Trees: a model with everything in PAST (pooled.py).

Rare groups are pulled toward the wider one, as if it had given them 2 more years.
pooled.py puts the scores in docs/model-scores.md.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from src.models import bench
from src.models.bench import RECENT, histories
from src.pipeline.load_bulletins import SERIES, month_number

AHEAD = 12
YEARS = 15
PULL = 24  # months
FAR = 1e9  # days: earlier or later than any date. pandas would read infinity as missing.
SAME = "Every cutoff the same"
KIND = "By table and kind"
CATEGORY = "By table and category"
TREES = "Trees"
METHODS = [SAME, KIND, CATEGORY, TREES]


def moved_back(df: pd.DataFrame) -> pd.DataFrame:
    """For each series and month: 1 if the cutoff moved back within AHEAD months, else 0. nan: not known yet."""
    closed = {key: set(month_number(rows[rows["is_unavailable"]])) for key, rows in df.groupby(SERIES)}
    parts = []
    for key, (first, days) in histories(df).items():
        values = days.copy()
        values[[month - first for month in closed[key]]] = -FAR
        later = pd.Series(values).fillna(FAR)[::-1].rolling(AHEAD).min()[::-1].shift(-1).to_numpy()
        parts.append(pd.DataFrame({**dict(zip(SERIES, key)), "month": first + np.arange(len(days)),
                                   "back_soon": np.where(np.isnan(later), np.nan, later < days)}))
    return pd.concat(parts, ignore_index=True)


def _rate(past: pd.DataFrame, rows: pd.DataFrame, by: list, wider: np.ndarray) -> np.ndarray:
    counts = past.groupby(by)["back_soon"].agg(["sum", "size"])
    found = rows[by].join(counts, on=by)[["sum", "size"]].fillna(0)
    return ((found["sum"] + PULL * wider) / (found["size"] + PULL)).to_numpy()


def _known(rows: pd.DataFrame, now: int) -> pd.DataFrame:
    return rows[(rows["month"] + AHEAD <= now) & rows["back_soon"].notna()]


def counted(rows: pd.DataFrame, now: int, year: pd.DataFrame) -> pd.DataFrame:
    """The chance for each row of `year` by the three ways that only count."""
    recent = _known(rows, now)
    recent = recent[recent["month"] >= now - 12 * YEARS]
    same = np.full(len(year), recent["back_soon"].mean())
    kind = _rate(recent, year, ["table_type", "employment"], same)
    return pd.DataFrame({SAME: same, KIND: kind, CATEGORY: _rate(recent, year, ["table_type", "category"], kind)},
                        index=year.index)


def latest(rows: pd.DataFrame, df: pd.DataFrame) -> dict:
    """For the Predictor: the chance now for each table and category ("FAD-EB2"), by the best way."""
    now = int(rows["month"].max())
    year = rows[rows["month"] == now]
    found = counted(rows.merge(moved_back(df), on=[*SERIES, "month"], how="left"), now, year)[CATEGORY]
    return dict(zip(year["table_type"] + "-" + year["category"], found))


def chances(rows: pd.DataFrame, now: int, year: pd.DataFrame, names: list) -> pd.DataFrame:
    """The chance for each row of `year`, by each method, from what was known in the month `now`."""
    past = _known(rows, now)
    trees = HistGradientBoostingClassifier(max_iter=100, learning_rate=0.04, max_leaf_nodes=6, min_samples_leaf=150,
                                           l2_regularization=10, random_state=0)
    trees.fit(past[names], past["back_soon"], sample_weight=past["weight"])
    return counted(rows, now, year).assign(**{TREES: trees.predict_proba(year[names])[:, 1]})


def replay(rows: pd.DataFrame, df: pd.DataFrame, names: list, since: int = RECENT) -> pd.DataFrame:
    """The chances given at the start of each fiscal year, and what happened."""
    rows = rows.merge(moved_back(df), on=[*SERIES, "month"], how="left")
    parts = []
    for start in range(since, int(rows["month"].max()) + 1, 12):
        year = rows[rows["month"].between(start, start + 11) & rows["back_soon"].notna()]
        if len(year):
            parts.append(year[["table_type", "category", "month", "now", "employment", "back_soon"]]
                         .join(chances(rows, start, year, names)))
    return pd.concat(parts).drop_duplicates(["table_type", "category", "month", "now", "back_soon"])


def report(rows: pd.DataFrame, df: pd.DataFrame, names: list) -> list[str]:
    found = replay(rows, df, names)
    off = found[["month"]].assign(ahead=AHEAD, **{name: (found[name] - found["back_soon"]) ** 2 for name in METHODS})
    table = []
    for name in METHODS:
        ratio, low, high = bench.compare(off, name, AHEAD, SAME)
        table.append([name, f"{off[name].mean():.3f}", "" if name == SAME else f"{ratio:.2f} ({low:.2f} to {high:.2f})"])
    groups = [[f"{'Employment' if work else 'Family'}, {'Dates for Filing' if code == 'DFF' else 'Final Action Dates'}",
               f"{part[KIND].mean():.0%}", f"{part[CATEGORY].mean():.0%}", f"{part[TREES].mean():.0%}",
               f"{part['back_soon'].mean():.0%}", f"{len(part):,}"]
              for (code, work), part in found.groupby(["table_type", "employment"], sort=False)]
    return ["## How likely is a move backward within a year?", "",
            "This counts an earlier date, or no visas at all, in one of the next 12 bulletins. [risk.py](../src/models/risk.py)",
            "explains the four ways to give a chance. The error is the average of (chance - what happened)², where what",
            "happened is 1 or 0. Lower is better. All since October 2015.", "",
            *bench._markdown(["", "Error", "Divided by the first"], table),
            "**The average chance given, and how often it happened**", "",
            *bench._markdown(["", KIND, CATEGORY, TREES, "It happened", "Cases"], groups)]
