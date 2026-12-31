# Naming Conventions: GreenCard Compass

**Last Updated:** February 2026

---

## File and Folder Naming

- Use `kebab-case` for documentation files: `data-sources.md`, `project-plan.md`
- Use `snake_case` for Python files: `scrape_bulletin.py`, `baseline_ols.py`
- Use `snake_case` for CSV/data files: `bulletin_timeseries.csv`, `political_context.csv`
- Use descriptive prefixes for numbered notebooks: `01_eda.ipynb`, `02_feature_engineering.ipynb`

---

## Category and country codes

The full lists, with the bulletin's own row labels, are in `src/pipeline/codes.py`.

- EB-5 changed in May 2022. `EB5NR` and `EB5RC` (non-regional and regional center) end in April 2022.
  `EB5U`, `EB5R`, `EB5HU` and `EB5I` start in May 2022. They are not joined into one series.
- Before October 2015, `EB5NR` is the row "5th" and `EB5RC` is "5th Pilot Programs". For some years one row
  stood for both.
- `EB3A` (Schedule A workers) had its own row from July 2005 to January 2007.
- `NCA` (El Salvador, Guatemala and Honduras) and `VNM` (Vietnam) had their own columns for some years.
  Outside those years, `ROW` applies to them.

---

## Table Type Codes

| Code | Description |
|---|---|
| FAD | Final Action Dates (Table A) |
| DFF | Dates for Filing (Table B) |

---

## Date Formats

- All processed dates stored as `YYYY-MM-DD` (ISO 8601)
- Raw dates from DOS bulletins in format `01JAN18` or `01JAN2018` must be converted on ingest
- Fiscal year convention: FY2026 = October 2025 - September 2026
- Fiscal month: 1 = October, 2 = November, ..., 12 = September

---

## Column Naming in DataFrames

```python
# Standard columns in bulletin_timeseries.csv
bulletin_year        # int: calendar year of publication (e.g., 2026)
bulletin_month       # int: calendar month of publication (1-12)
fiscal_year          # int: US fiscal year (e.g., 2026 for Oct 2025-Sep 2026)
fiscal_month         # int: month within fiscal year (1=Oct, 12=Sep)
table_type           # str: 'FAD' or 'DFF'
category             # str: category code (e.g., 'EB2', 'F1')
chargeability        # str: country code (e.g., 'IND', 'ROW')
priority_date        # date: cutoff date (None if is_current or is_unavailable)
is_current           # bool: True if value was 'C'
is_unavailable       # bool: True if value was 'U'
delta_days           # int: days advanced from prior month (negative = retrogression)
```
