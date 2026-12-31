from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _run_from_the_repository(monkeypatch):
    """The code reads its data by paths relative to the repository."""
    monkeypatch.chdir(ROOT)
