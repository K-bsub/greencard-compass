from pathlib import Path

import pytest

from src.models import pooled

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _forecast_the_same_data_once():
    """The pooled model needs half a minute or more, so tests with the same data share its forecasts."""
    make, done = pooled.moves, {}

    def moves(rows):
        key = len(rows), rows["month"].max(), rows["now"].sum(), rows["speed_10"].sum()
        if key not in done:
            done[key] = make(rows)
        return done[key].copy()
    pooled.moves = moves
    yield
    pooled.moves = make


@pytest.fixture(autouse=True)
def _run_from_the_repository(monkeypatch):
    """The code reads its data by paths relative to the repository."""
    monkeypatch.chdir(ROOT)
