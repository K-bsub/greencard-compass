# Data Sources: GreenCard Compass

**Last Updated:** December 30, 2026

---

## Primary Data Sources

### 1. US Department of State - Monthly Visa Bulletin

| Attribute | Value |
|---|---|
| Publisher | US Department of State, Bureau of Consular Affairs |
| URL | https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html |
| Coverage here | Final Action Dates since October 2014, Dates for Filing since October 2015 |
| Update frequency | Monthly, usually in the middle of the month before |
| License | US government public domain |

**How it is read:** travel.state.gov does not serve bulletins to scripts, so
`src/pipeline/load_bulletins.py` reads
[armanckeser/visa-bulletin-data](https://github.com/armanckeser/visa-bulletin-data) (data CC0, code
MIT). `data/processed/bulletin_source.json` names the exact version used. The 12 bulletins from
October 2014 to September 2015 are in `data/raw/bulletins/fy2015_final_action.csv`, read from
travel.state.gov in March 2026. They have no Dates for Filing (the table did not exist yet), and lack
the rows for religious workers and for EB-5 targeted areas.

**Checked on December 30, 2026:**
- All 131 bulletins that the source keeps as web pages were read again with
  `src/pipeline/parse_bulletin_page.py`. All 19,641 cells were the same.
- The 5 it keeps as PDFs (August to November 2026 and January 2027) were compared by row. All were the same.
- One correction is made on loading. From June 2022 the source files the row "5th Unreserved
  (including C5, T5, I5, R5)" under a code meant for May 2022 only.

**The backup is a page that you save from your browser** into `data/raw/bulletins/` (Ctrl+S, "Webpage,
HTML Only", any file name). It adds a month that the source lacks, even if the source is gone. If the
source has the month too, both must agree. The January 2027 page, saved this way, matched all 150 values.

**The update stops** on an unknown row, country or cell, a missing month, a change to a past bulletin, or a
saved page that differs from the source.

**It runs every day on GitHub** (`.github/workflows/update.yml`), and tells you through issues:

| Issue | What to do |
|---|---|
| Check the (month) bulletin | Compare its five values with the official page, then close it |
| The daily bulletin update failed | Read the message. The issue closes itself when an update works |
| The (month) bulletin is late | Opens after the 25th. If the official page has it, save it and upload it with the link in the issue. The issue closes itself when the bulletin is added |

To run it now, or to accept a change to a past bulletin: Actions tab, **Update bulletins**, **Run
workflow**. New data is committed on GitHub, so pull before you work on your computer. GitHub turns off
the daily run after 60 days without any commit, and you can turn it on again in the same place.

---

### 2. USCIS - I-485 Pending Inventory Reports

| Attribute | Value |
|---|---|
| Publisher | US Citizenship and Immigration Services (USCIS) |
| URL | https://www.uscis.gov/tools/reports-and-studies/immigration-and-citizenship-data |
| Coverage | FY2015-present (quarterly, with some gaps) |
| Format | Excel (.xlsx) |
| Update frequency | Quarterly (1-3 month lag) |
| License | US government public domain |
| Access method | Manual download + automated where possible |

**Contents:**
- Count of pending I-485 adjustment of status applications
- Broken down by preference category and country of chargeability
- Priority date cohort breakdown (how many applications are ahead of each cutoff date)

**Notes:**
- This is the strongest demand-side signal in the model
- Data availability before FY2015 is limited; earlier quarters may not be broken down by country/category

---

### 3. DOS - Annual Report of the Visa Office

| Attribute | Value |
|---|---|
| Publisher | US Department of State, Bureau of Consular Affairs |
| URL | https://travel.state.gov/content/travel/en/legal/visa-law0/visa-statistics/immigrant-visa-statistics/report-of-the-visa-office.html |
| Coverage | FY1992-present (annual) |
| Format | PDF with tables; some years have Excel supplements |
| Update frequency | Annual (published ~6-12 months after fiscal year end) |
| License | US government public domain |
| Access method | Manual download |

**Contents:**
- Exact count of immigrant visas issued by preference category and nationality
- Used as ground truth for: actual annual visa consumption by country/category; calibrating cap calculator

---

### 4. DOS - Monthly Immigrant Visa Issuances

| Attribute | Value |
|---|---|
| Publisher | US Department of State |
| URL | https://travel.state.gov/content/travel/en/legal/visa-law0/visa-statistics/immigrant-visa-statistics/monthly-immigrant-visa-issuances.html |
| Coverage | FY2017-present (monthly) |
| Format | Excel (.xlsx) |
| Update frequency | Monthly (1-2 month lag) |
| License | US government public domain |
| Access method | Automated scraping of Excel files |

**Contents:**
- Immigrant visas issued each month by category and nationality
- Used to estimate: remaining annual visa supply (for cap calculator); consumption pace within fiscal year

---

### 5. National Visa Center (NVC) - Monthly Pending Inventory

| Attribute | Value |
|---|---|
| Publisher | US Department of State, National Visa Center |
| URL | https://travel.state.gov/content/travel/en/legal/visa-law0/visa-statistics/immigrant-visa-statistics/monthly-immigrant-visa-issuances.html |
| Coverage | Recent years (monthly) |
| Format | HTML / Excel |
| Update frequency | Monthly |
| License | US government public domain |
| Access method | Web scraping |

**Contents:**
- Pending cases at NVC awaiting consular appointment
- Broken down by preference category and country
- Additional demand signal; captures consular processing pipeline

---

## Context / Feature Data Sources

### 6. Federal Reserve Economic Data (FRED)

| Attribute | Value |
|---|---|
| Publisher | Federal Reserve Bank of St. Louis |
| URL | https://fred.stlouisfed.org |
| API | https://fred.stlouisfed.org/docs/api/fred/ |
| Python library | `fredapi` (pip install fredapi) |
| License | Publicly available; free API key required |
| Access method | `fredapi` Python library |

**Series used:**

| FRED Series ID | Description | Frequency |
|---|---|---|
| UNRATE | Civilian unemployment rate (%) | Monthly |
| A191RL1Q225SBEA | Real GDP growth rate (QoQ, %) | Quarterly |
| USREC | US recession indicator (NBER dates) | Monthly |

---

### 7. Political Context - Manual CSV

| Attribute | Value |
|---|---|
| Source | Compiled from Wikipedia, Ballotpedia, Congress.gov, Federal Register |
| File | `data/raw/political_context/political_context.csv` |
| Coverage | January 1992-present (monthly) |
| Format | CSV |
| Access method | Manual curation |

**Schema:**

```
year: int
month: int (1-12)
president: str (name)
wh_party: str (D or R)
senate_majority: str (D or R or I-D or I-R)
house_majority: str (D or R)
senate_seats_d: int
senate_seats_r: int
house_seats_d: int
house_seats_r: int
active_immigration_eo: str (description or blank)
eo_restrictive: bool (True = restrictive of immigrant visas)
gov_shutdown: bool (True = federal government shutdown active)
notes: str (any notable immigration policy events this month)
```

**Key events to encode (non-exhaustive):**
- Clinton era (1993-2001): Immigration Act of 1990 newly in effect; IIRAIRA 1996
- Bush era (2001-2009): Post-9/11 USCIS reorganization; Real ID Act
- Obama era (2009-2017): DACA (2012); various executive actions on enforcement
- Trump era (2017-2021): EO 13769 (travel ban, Jan 2017); EO 10014 (immigrant visa suspension, Apr 2020)
- Biden era (2021-2025): Rescission of Trump EOs; Parole programs; EB-5 Reform Act (2022)
- Trump era (2025-): New executive actions (to be updated monthly)

---

## Citing This Project

If you use GreenCard Compass data or methodology in your own work, please cite:

```
K-bsub. (2026). GreenCard Compass: Predicting US immigrant visa priority date movement.
GitHub repository. https://github.com/K-bsub/greencard-compass
```

Primary data should be cited directly at their original sources (DOS, USCIS) as listed above.
