from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _run_from_the_repository(monkeypatch):
    """The code reads its data by paths relative to the repository."""
    monkeypatch.chdir(ROOT)


@pytest.fixture(scope="session")
def bulletins() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data/processed/bulletin_timeseries.csv")
    df["priority_date"] = pd.to_datetime(df["priority_date"]).dt.date
    return df
