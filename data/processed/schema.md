# Data Schema: GreenCard Compass

**Last Updated:** December 2026

---

## `data/processed/bulletin_timeseries.csv`

One row per cell of each bulletin. Built by `src/pipeline/load_bulletins.py`.

| Column | Type | Description | Example |
|---|---|---|---|
| `bulletin_year`, `bulletin_month` | int | The month the bulletin is for | 2027, 1 |
| `fiscal_year`, `fiscal_month` | int | US fiscal year, and month in it (1 = October) | 2027, 4 |
| `table_type` | str | `FAD` (Final Action Dates) or `DFF` (Dates for Filing) | FAD |
| `category`, `chargeability` | str | Codes from `src/pipeline/codes.py` | EB2, IND |
| `priority_date` | date | The cutoff. Empty if Current or Unavailable | 2014-03-01 |
| `is_current`, `is_unavailable` | bool | The bulletin shows C or U | False |
| `delta_days` | int | Days since the cutoff of the month before, negative if it moved back. Empty if either month has no date | 120 |

---

## `data/processed/inventory.csv`

People waiting for an employment green card inside the United States. Built by `src/pipeline/inventory.py`.

| Column | Type | Description | Example |
|---|---|---|---|
| `as_of` | date | The day of the USCIS report. `reports.csv` says when it came out | 2026-10-05 |
| `category`, `chargeability` | str | Codes from `src/pipeline/codes.py`. `EB5` is every kind of EB-5, until 2019. `EB5SA` is its three set asides, in some reports of 2024 | EB2, IND |
| `priority` | str | Month of the priority date. `<2017-03` is every March before 2017 | 2014-03 |
| `pending` | int | People waiting | 188 |
| `hidden` | int | How many numbers from 1 to 10 USCIS hides here. They are not in `pending` | 0 |

---

## `data/processed/economy.csv`

What was public on the first day of each month. Built by `src/pipeline/economy.py`, which explains the columns.

---

## `data/forecasts/2027-01.json`

What the Predictor said with the bulletin of that month. One file for each month since January 2027, never changed
later. Built by `src/pipeline/save_forecast.py`, which explains it.

---

## `data/raw/visa_limits.csv` and `data/raw/events.csv`

Made by hand. See section 4 of [data-sources.md](../../docs/data-sources.md).
