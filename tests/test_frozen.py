"""
The Predictor's method is frozen since week 14. These tests fail when an answer changes.

They use made-up bulletins, so that new or corrected bulletins don't matter. If you change the
method on purpose: score it first (docs/wait-scores.md, docs/model-scores.md), write in
docs/plan-20-weeks.md why it is better, save the new answers with

    python -m tests.test_frozen

and update docs/methodology.md and site/help/predictor/index.html.
"""

import json
import re

import numpy as np
import pandas as pd
import pytest

from src.models import bench, pooled, risk, wait
from src.pipeline.load_bulletins import month_name
from tests.conftest import ROOT

ANSWERS = ROOT / "tests/frozen_answers.json"


def bulletins() -> pd.DataFrame:
    """12 cutoffs from 1996 to 2023 that move, stop, jump, fall, and are sometimes Current or Unavailable."""
    random, months, parts = np.random.default_rng(14), pd.period_range("1996-01", "2023-12", freq="M"), []
    for table, late in (("FAD", 0), ("DFF", 300)):
        for category, pace in (("EB2", 24), ("EB3S", 18), ("F4", 12)):
            for country in ("IND", "CHN"):
                kind = random.choice(4, len(months), p=[0.5, 0.42, 0.05, 0.03])  # move, stop, jump, fall
                sizes = random.gamma(2, pace, len(months)) * np.choose(kind, [1, 0, 8, -12])
                days = np.minimum(np.cumsum(sizes) + late - 2500, 30.4 * np.arange(len(months)) - 200).round()
                mark = random.choice(3, len(months), p=[0.97, 0.01, 0.02])  # a date, Current, Unavailable
                parts.append(pd.DataFrame({
                    "bulletin_year": months.year, "bulletin_month": months.month,
                    "table_type": table, "category": category, "chargeability": country,
                    "priority_date": (pd.Timestamp("1996-01-01") + pd.to_timedelta(days, unit="D")).where(mark == 0),
                    "is_current": mark == 1, "is_unavailable": mark == 2}))
    return pd.concat(parts, ignore_index=True)


def settings() -> dict:
    """Small changes to these may not show in the answers, so they are compared too."""
    names = {bench: ["HORIZONS", "HISTORY", "RECENT"], pooled: ["PAST", "SINCE", "LEAST", "TREES"],
             risk: ["AHEAD", "YEARS", "PULL"],
             wait: ["GAPS", "SPEED_YEARS", "LEARN_YEARS", "LONGEST_GUESS", "HORIZON", "SHARES", "WITHIN", "ALIKE", "LEAST"]}
    found = {f"{module.__name__.split('.')[-1]}.{name}": getattr(module, name) for module in names for name in names[module]}
    return json.loads(json.dumps(found, default=lambda array: array.tolist()))


def make() -> dict:
    return wait.forecast(bulletins()) | {"settings": settings()}


@pytest.fixture(scope="module")
def answers():
    return make(), json.loads(ANSWERS.read_text(encoding="utf-8"))


def _numbers(rows):
    return np.array([[999 if value is None else value for value in row] for row in rows], float)


def test_the_settings_are_the_same(answers):
    now, saved = answers
    assert now["settings"] == saved["settings"]


def test_the_forecasts_are_the_same(answers):
    now, saved = answers
    assert now["cutoffs"].keys() == saved["cutoffs"].keys() and len(saved["cutoffs"]) >= 8
    for name, about in saved["cutoffs"].items():
        # Another computer may round differently, so a few days are allowed
        np.testing.assert_allclose(now["cutoffs"][name]["path"], about["path"], rtol=0.002, atol=3, err_msg=name)
        assert now["cutoffs"][name]["speed"] == about["speed"]
        assert now["cutoffs"][name].get("off") == pytest.approx(about.get("off"), abs=2)


def test_the_ranges_and_chances_are_the_same(answers):
    now, saved = answers
    np.testing.assert_allclose(_numbers(now["ranges"]), _numbers(saved["ranges"]), atol=1)
    np.testing.assert_allclose(_numbers(now["chances"]), _numbers(saved["chances"]), atol=0.02)
    assert now["back"] == pytest.approx(saved["back"], abs=0.011)
    assert now["inside"] == pytest.approx(saved["inside"], abs=0.02)
    assert now["far"] == pytest.approx(saved["far"], abs=0.03)
    assert now["hopeful"] == pytest.approx(saved["hopeful"], abs=0.03)
    assert now["made"] == saved["made"] and now["since"] == saved["since"]


def test_the_method_page_has_the_settings_of_the_code():
    def words(name, value):
        if name in ("bench.RECENT", "pooled.SINCE"):
            return f"{pd.Timestamp(month_name(value)):%B %Y}"
        return ", ".join(map(str, value)) if isinstance(value, list) else str(value)

    code = settings()
    known = code.pop("pooled.PAST")
    code |= {f"pooled.TREES.{name}": value for name, value in code.pop("pooled.TREES").items()}
    page = (ROOT / "docs/methodology.md").read_text(encoding="utf-8")
    assert dict(re.findall(r"^\| `(\w+\.[\w.]+)` \| (.+?) \|", page, re.M)) == {name: words(name, value) for name, value in code.items()}
    assert re.findall(r"^\| `(\w+)` \|", page, re.M) == known


if __name__ == "__main__":
    ANSWERS.write_text(json.dumps(make(), separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"Saved {ANSWERS}")
