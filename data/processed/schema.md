# Data Schema: GreenCard Compass

**Last Updated:** February 2026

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

## `data/processed/i485_pending.csv`

USCIS quarterly I-485 pending inventory by category and country.

| Column | Type | Description |
|---|---|---|
| `report_year` | int | Calendar year of report |
| `report_quarter` | int | Quarter (1-4) |
| `category` | str | Preference category code |
| `chargeability` | str | Country code |
| `pending_count` | int | Number of pending I-485 applications |
| `source_url` | str | URL of USCIS report |

---

## `data/processed/macro_features.csv`

Monthly macroeconomic and political context features.

| Column | Type | Description |
|---|---|---|
| `year` | int | Calendar year |
| `month` | int | Calendar month (1-12) |
| `wh_party` | int | 0=Democrat, 1=Republican in White House |
| `senate_majority` | int | 0=Democrat, 1=Republican |
| `house_majority` | int | 0=Democrat, 1=Republican |
| `eo_restrictive` | int | 1 if restrictive immigration EO active |
| `gov_shutdown` | int | 1 if government shutdown active |
| `unemployment_rate` | float | FRED UNRATE (%) |
| `gdp_growth_qoq` | float | FRED A191RL1Q225SBEA (%) |
| `recession` | int | 1 if NBER recession active |

---

## `data/raw/political_context/political_context.csv`

Raw political context data (manually curated).

See `docs/political-features.md` for full schema and encoding guidance.
