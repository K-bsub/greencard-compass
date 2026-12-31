# Project Plan: GreenCard Compass

**Last Updated:** March 2026
**Status:** Phase 1 - Complete (except Streamlit Community Cloud deploy, deferred to Phase 3)

> Phases 2 and 3 are replaced by [plan-20-weeks.md](plan-20-weeks.md).

---

## Phased Roadmap

### Phase 1 - Data Pipeline + Baseline Model (v0.1)

**Goal:** Working dataset + simplest viable prediction

**Tasks:**
- [x] Repo setup and documentation scaffolding
- [x] Write DOS HTML bulletin scraper (`src/pipeline/scrape_bulletin.py`)
- [x] Write DOS PDF bulletin parser for pre-2015 data (`src/pipeline/parse_pdf_bulletin.py`)
- [x] Validate and clean full dataset (FY2015–FY2026; 8,365 rows, 14 categories, 5 countries)
- [x] Build `data/processed/bulletin_timeseries.csv`
- [x] Implement rolling OLS baseline model (`src/models/baseline_ols.py`)
- [x] Basic Streamlit app: Historical Trends + Priority Date Predictor pages
- [ ] Deploy to Streamlit Community Cloud *(deferred to Phase 3)*

**Success criteria:** App is live; shows accurate historical chart for any category/country; provides rolling average forecast with documented limitations.

---

### Phase 2 - Improved Models + Context Features (v0.2)

**Goal:** Better predictions with uncertainty quantification

**Tasks:**
- [ ] *(written, never run)* Fetch USCIS quarterly I-485 pending inventory (`src/pipeline/fetch_uscis_inventory.py`)
- [ ] *(written, never run)* Integrate FRED macroeconomic data (`src/pipeline/fetch_fred_data.py`)
- [x] Build political context CSV (`data/raw/political_context/`)
- [x] Feature engineering pipeline (`src/pipeline/build_features.py`)
- [ ] ARIMAX model with fiscal-year seasonality (`src/models/arimax_model.py`)
- [ ] Hidden Markov Model for regime detection (`src/models/hmm_model.py`)
- [ ] Retrogression binary classifier (`src/models/retrogression_classifier.py`)
- [ ] Rule-based annual cap constraint calculator (`src/utils/cap_calculator.py`)
- [ ] Ensemble combining all models (`src/models/ensemble.py`)
- [ ] Walk-forward validation analysis (`analysis/notebooks/03_model_evaluation.ipynb`)
- [ ] Add confidence intervals and retrogression risk to Streamlit app

**Success criteria:** Walk-forward validation MAE documented; app shows confidence intervals; retrogression risk score shown for all series.

---

### Phase 3 - Production + Full Coverage (v1.0)

**Goal:** Fully automated, production-quality public tool

**Tasks:**
- [ ] GitHub Actions workflow for monthly bulletin auto-update
- [ ] Full family-based category coverage (F1, F2A, F2B, F3, F4)
- [ ] Dates for Filing table (FY2015-present) added to all models
- [ ] Methodology transparency page in Streamlit app
- [ ] Complete `docs/final-report.md` with model performance findings
- [ ] Public launch announcement

**Success criteria:** App updates automatically each month with no manual intervention; all categories and countries covered; methodology fully documented.

---

## Architecture Decisions Log

| Date | Decision | Rationale |
|---|---|---|
| Feb 2026 | Python throughout | User's primary language; all required libraries available |
| Feb 2026 | Streamlit for app framework | Python-native; free hosting on Streamlit Community Cloud; no frontend expertise required |
| Feb 2026 | SQLite for local dev | Lightweight, no server required; can migrate to PostgreSQL later if needed |
| Feb 2026 | All EB + family categories from start | Complete tool is more useful; data pipeline cost is the same |
| Feb 2026 | Historical depth: FY1992 | Full bulletin archive available; political features start same year |
| Feb 2026 | Political features included | Party control correlates with enforcement posture and USCIS rulemaking pace |

---

## Key Constraints

- **Data:** ~120-240 monthly observations per series (small by ML standards)
- **Retrogression:** Structural breaks cannot be reliably predicted; communicate as risk score
- **No official API:** All DOS/USCIS data must be scraped or manually downloaded
- **Legal:** App must carry disclaimer that it is not legal advice
