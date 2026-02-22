# Data Schema: GreenCard Compass

**Last Updated:** February 2026

---

## `data/processed/bulletin_timeseries.csv`

Main structured dataset of all Visa Bulletin cutoff dates.

| Column | Type | Description | Example |
|---|---|---|---|
| `bulletin_year` | int | Calendar year bulletin was published | 2026 |
| `bulletin_month` | int | Calendar month bulletin was published (1-12) | 2 |
| `fiscal_year` | int | US fiscal year (Oct-Sep; FY2026 = Oct 2025-Sep 2026) | 2026 |
| `fiscal_month` | int | Month within fiscal year (1=Oct, 12=Sep) | 5 |
| `table_type` | str | `FAD` (Final Action Dates) or `DFF` (Dates for Filing) | FAD |
| `category` | str | Preference category code (see naming-conventions.md) | EB2 |
| `chargeability` | str | Country chargeability code | IND |
| `priority_date` | date (YYYY-MM-DD) | Cutoff date; null if is_current or is_unavailable | 2013-09-01 |
| `is_current` | bool | True if bulletin showed 'C' (no backlog) | False |
| `is_unavailable` | bool | True if bulletin showed 'U' (category closed) | False |
| `delta_days` | int | Days advanced from prior month (negative = retrogression) | 14 |
| `source_url` | str | URL of the DOS bulletin page this row was parsed from | https://... |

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
