# Project Proposal: GreenCard Compass

> This is the first idea of the project, from February 2026. Much of it was built differently: the
> [20-week plan](plan-20-weeks.md) says what was decided, and the [method](methodology.md) how the forecasts are made.

**Date:** February 2026
**Author:** K-bsub
**Status:** Approved - In Development

---

## Problem Statement

Approximately 1.8 million employment-based green card applicants (primarily from India and China) face multi-decade waits for their priority dates to become "current." No publicly available tool combines:

1. Full historical Visa Bulletin data (FY1992-present)
2. USCIS administrative demand data (I-485 pending inventory)
3. Political and macroeconomic context features
4. Honest uncertainty quantification (confidence intervals, retrogression risk)

Existing tools either use simple rolling averages, are commercial/closed-source, or cover only a subset of categories and countries.

---

## Proposed Solution

A Python-based prediction app that:
- Ingests monthly DOS Visa Bulletins back to FY1992 and keeps current via automated scraping
- Incorporates USCIS quarterly I-485 pending inventory as a demand signal
- Models political context (party control of government, executive orders, major policy events) and macroeconomic conditions (unemployment, GDP) as features
- Implements a layered ensemble: rolling OLS -> ARIMAX -> Hidden Markov Model + rule-based cap constraints
- Presents results via an interactive Streamlit web app with confidence intervals and retrogression probability scores

---

## Scope

**Categories covered:**
- Employment-Based: EB-1A, EB-1B, EB-1C, EB-2, EB-3 (Skilled), EB-3 (Professional), EB-3 (Other Workers), EB-4, EB-5
- Family-Based: F1, F2A, F2B, F3, F4

**Countries covered:**
- India, China (mainland-born), Mexico, Philippines, Rest of World (all chargeability areas)

**Historical depth:** FY1992-present (Final Action Dates); FY2015-present (Dates for Filing)

---

## Feasibility Assessment

| Dimension | Assessment |
|---|---|
| Data availability | High - DOS bulletins publicly archived to 1992; open-source scrapers exist |
| Short-term prediction (1-3 mo) | Moderate - structural factors (fiscal year, pending inventory) are predictable |
| Long-term prediction (6-12 mo) | Low-to-moderate - retrogression and policy shocks limit accuracy |
| Political feature value | Moderate - party control correlates with enforcement posture and rulemaking pace |
| Hosting complexity | Low - Streamlit Community Cloud, free, deploys from GitHub |

---

## Key Risks

1. **Retrogression unpredictability** - dates can jump backward without warning; model must communicate this risk rather than hide it
2. **Policy shocks** - executive orders, legislative changes create structural breaks in time series
3. **Data sparsity** - ~120-240 monthly data points per series; limits ML model complexity
4. **Disclaimer requirement** - tool must clearly state it is not legal advice

---

## References

See `docs/references.md` for full citation list.
