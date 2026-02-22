# Naming Conventions: GreenCard Compass

**Last Updated:** February 2026

---

## File and Folder Naming

- Use `kebab-case` for documentation files: `data-sources.md`, `project-plan.md`
- Use `snake_case` for Python files: `scrape_bulletin.py`, `baseline_ols.py`
- Use `snake_case` for CSV/data files: `bulletin_timeseries.csv`, `political_context.csv`
- Use descriptive prefixes for numbered notebooks: `01_eda.ipynb`, `02_feature_engineering.ipynb`

---

## Category Codes (used in all datasets)

### Employment-Based
| Code | Description |
|---|---|
| EB1A | EB-1A Extraordinary Ability |
| EB1B | EB-1B Outstanding Professors/Researchers |
| EB1C | EB-1C Multinational Managers/Executives |
| EB2 | EB-2 Advanced Degree / Exceptional Ability (incl. NIW) |
| EB3S | EB-3 Skilled Workers |
| EB3P | EB-3 Professionals |
| EB3O | EB-3 Other Workers (formerly "Unskilled") |
| EB4 | EB-4 Special Immigrants |
| EB5U | EB-5 Unreserved |
| EB5R | EB-5 Rural Set-Aside |
| EB5HU | EB-5 High Unemployment Set-Aside |
| EB5I | EB-5 Infrastructure Set-Aside |

### Family-Based
| Code | Description |
|---|---|
| F1 | F1 Unmarried Sons/Daughters of US Citizens |
| F2A | F2A Spouses and Children of LPRs |
| F2B | F2B Unmarried Sons/Daughters (21+) of LPRs |
| F3 | F3 Married Sons/Daughters of US Citizens |
| F4 | F4 Brothers/Sisters of US Citizens |

---

## Country / Chargeability Codes

| Code | Description |
|---|---|
| ROW | All Chargeability Areas Except Those Listed (Rest of World) |
| IND | India |
| CHN | China (mainland-born) |
| MEX | Mexico |
| PHL | Philippines |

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
