"""
Keep what the Predictor said each month, to compare it with the real dates later.

    python -m src.pipeline.save_forecast

Writes data/forecasts/2027-01.json for the latest bulletin. It has what site/data/forecast.json
has (export_site.py explains it), and "now": the cutoffs that the forecast started from.

A month that is saved is never changed, even if the bulletin is corrected or the method is
improved later. Otherwise the record would not show what people were told.
"""

import json
from pathlib import Path

import pandas as pd

from src.models.wait import forecast
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read

FOLDER = Path("data/forecasts")


def save(df: pd.DataFrame, folder: Path = FOLDER) -> Path | None:
    """Save the forecast of the latest month. None: it was saved before."""
    number = month_number(df)
    path = folder / f"{month_name(number.max())}.json"
    if path.exists():
        return None
    found = forecast(df)
    latest = df[number == number.max()]
    dates = dict(zip(latest[SERIES].agg("-".join, axis=1), latest["priority_date"].dt.strftime("%Y-%m-%d")))
    found["now"] = {name: dates[name] for name in found["cutoffs"]}
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return path


if __name__ == "__main__":
    saved = save(read(OUTPUT))
    print(f"Saved {saved}" if saved else "The forecast of this month was saved before")
