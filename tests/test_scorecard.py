"""The scorecard compares saved forecasts with what really came later, and only when the time is over."""

import json

import numpy as np
import pandas as pd
import pytest

from src.models.scorecard import REPORT, backs, moves, report, saved, summary, waits
from src.pipeline.load_bulletins import OUTPUT, month_number, read, with_movement
from tests.conftest import ROOT

MADE = 2027 * 12  # January 2027
START = pd.Timestamp("2014-03-01")


def bulletins(*days, country="IND"):
    """Cutoffs from January 2027 on: days after START, or "C", "U"."""
    rows = [{"bulletin_year": 2027 + i // 12, "bulletin_month": i % 12 + 1, "table_type": "FAD", "category": "EB2",
             "chargeability": country, "priority_date": pd.NaT if isinstance(d, str) else START + pd.Timedelta(d, "D"),
             "is_current": d == "C", "is_unavailable": d == "U"} for i, d in enumerate(days)]
    return with_movement(pd.DataFrame(rows))


def forecast(*countries, path=(10, 20, 30), ranges=((2, 3, 4),) * 60, back=0.25):
    names = [f"FAD-EB2-{country}" for country in countries or ["IND"]]
    return [{"made": "2027-01", "cutoffs": {n: {"path": [*path] + [path[-1]] * (60 - len(path))} for n in names},
             "now": dict.fromkeys(names, "2014-03-01"), "ranges": [list(r) for r in ranges], "back": {"FAD-EB2": back}}]


def test_a_forecast_is_compared_with_its_own_month():
    found = moves(bulletins(0, 15, 15), forecast())
    assert list(found["ahead"]) == [1, 2]
    assert list(found["off"]) == [5, 5] and list(found["still"]) == [15, 15]


def test_a_month_without_a_date_is_left_out():
    assert list(moves(bulletins(0, "U", 30, "C"), forecast())["ahead"]) == [2]


def test_countries_with_the_same_date_count_once():
    both = pd.concat([bulletins(0, 15), bulletins(0, 15, country="ROW")])
    found = moves(both, forecast("IND", "ROW"))
    assert list(found["chargeability"]) == ["ROW"]


def test_a_wait_ends_when_the_cutoff_is_later_than_the_date():
    found = waits(bulletins(0, 15, 16, "U"), forecast()).set_index("gap")["actual"]
    assert found[15] == 2  # the same day isn't enough
    assert np.isinf(found[found.index > 16]).all()


def test_current_ends_every_wait():
    assert (waits(bulletins(0, "U", "C"), forecast())["actual"] == 2).all()


def test_only_finished_parts_of_a_range_are_judged():
    text = report(bulletins(0, 0), forecast())
    row = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| Ended")}
    assert "| 0% | 1 |" in row["Ended before the range"]
    assert "not known yet" in row["Ended by the middle month"] and "not known yet" in row["Ended by the end of the range"]


def test_moving_back_is_judged_after_a_year():
    assert backs(bulletins(0, -5, *[0] * 10), forecast()).empty
    assert list(backs(bulletins(0, -5, *[0] * 11), forecast())["moved"]) == [True]
    assert list(backs(bulletins(0, *[0] * 12), forecast())["moved"]) == [False]


def test_the_sentence_is_only_about_the_latest_bulletin():
    assert "off by 5.0 days" in summary(bulletins(0, 15), forecast())
    assert summary(bulletins(0), forecast()) == ""
    assert summary(bulletins(0, 15, 15), forecast()) == ""  # nothing was saved in February


def test_without_a_later_bulletin_there_is_no_result():
    assert "There is no result yet" in report(bulletins(0), forecast())


@pytest.mark.parametrize("path", sorted((ROOT / "data/forecasts").glob("*.json")), ids=lambda path: path.stem)
def test_a_saved_forecast_starts_from_the_real_cutoffs(path):
    df, made = read(ROOT / OUTPUT), json.loads(path.read_text(encoding="utf-8"))
    year, month = map(int, made["made"].split("-"))
    dates = df[(month_number(df) == year * 12 + month - 1) & df["priority_date"].notna()]
    real = {f"{r.table_type}-{r.category}-{r.chargeability}": f"{r.priority_date:%Y-%m-%d}" for r in dates.itertuples()}
    assert path.stem == made["made"] and made["now"] == {name: real[name] for name in made["cutoffs"]}


def test_the_report_is_up_to_date():
    """If this fails: python -m src.models.scorecard --write"""
    text = (ROOT / REPORT).read_text(encoding="utf-8")
    assert text == report(read(ROOT / OUTPUT), saved(ROOT / "data/forecasts"))
