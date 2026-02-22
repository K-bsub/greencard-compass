# Methodology: GreenCard Compass

**Version:** 0.1 (Phase 1)
**Last Updated:** February 2026

---

## Overview

GreenCard Compass uses a layered ensemble of statistical and rule-based models to predict when an immigrant visa priority date will become current. Each layer adds information or corrects for known limitations of the previous layer.

---

## Data Sources

See `docs/data-sources.md` for full details. Primary inputs to the models:

1. **Monthly Visa Bulletin cutoff dates** (target variable + primary feature)
2. **USCIS I-485 pending inventory** (demand signal)
3. **DOS immigrant visa issuances** (consumption signal; used to estimate remaining annual supply)
4. **Political context features** (party control, executive orders, shutdowns)
5. **FRED macroeconomic data** (unemployment, GDP growth)

---

## Target Variable

For each bulletin month `t`, category `c`, and chargeability country `k`:

```
delta_t = priority_date(t, c, k) - priority_date(t-1, c, k)
```

This is the **monthly advancement in days**. Positive = advancement; negative = retrogression; zero = hold.

The prediction task is to forecast `delta_{t+1}` (and cumulative future `delta` to estimate when a specific priority date becomes current).

Special handling:
- `C` (Current) -> treated as a very large future date (no backlog); delta is undefined/excluded
- `U` (Unavailable) -> treated as null; excluded from regression
- Transitions into/out of `C` or `U` are modeled separately

---

## Model Architecture

### Layer 1: Rolling OLS Baseline

A rolling ordinary least squares regression over the most recent `W` months (default W=12):

```
delta_t = alpha + beta*t + gamma*fiscal_month + epsilon
```

Features:
- `t`: time index (captures trend)
- `fiscal_month`: 1-12 (October = 1); captures the annual fiscal year cycle

Output: Point estimate of `delta_{t+1}`

Strengths: Interpretable; handles monotonic advancement well
Weaknesses: Cannot predict retrogression; ignores exogenous features

---

### Layer 2: ARIMAX

ARIMA with exogenous regressors extends the baseline to capture autocorrelation structure and include demand-side features.

Model order determined by AIC minimization on training data.

Exogenous regressors:
- `fiscal_month` (seasonal cycle)
- `i485_pending_count` (USCIS quarterly demand)
- `retrogression_dummy` (binary; was last month a retrogression?)
- `political_party_wh` (0=Democrat, 1=Republican in White House)
- `unemployment_rate` (FRED, lagged 1 month)
- `eo_active` (binary; is a restrictive immigration EO currently in effect?)

Output: Point estimate + prediction interval

---

### Layer 3: Hidden Markov Model (Regime Detection)

An HMM with 4 hidden states representing the visa bulletin "regime":

| State | Description | Typical delta |
|---|---|---|
| 0 | Slow/hold | 0-2 weeks/month |
| 1 | Normal advance | 2-6 weeks/month |
| 2 | Surge (fiscal year end) | >6 weeks/month |
| 3 | Retrogression | <0 (negative) |

The HMM assigns a probability distribution over states for each month. State 3 probability is the **retrogression risk score** shown to users.

---

### Layer 4: Rule-Based Cap Constraint

Applies hard upper bounds derived from statutory rules:

1. Annual EB numerical limit: ~140,000 (adjusted for unused family-based numbers)
2. Per-country cap: 7% of combined EB + family-based annual limit (~25,620)
3. Per-category allocation: EB-1=28.6%, EB-2=28.6%, EB-3=28.6%, EB-4=7.1%, EB-5=7.1%
4. Spillover: Unused EB-1 numbers flow to EB-2, unused EB-2 to EB-3, etc.
5. Fiscal year remaining: Estimated from DOS monthly issuance statistics

If the ensemble of Layers 1-3 predicts an advancement greater than what the remaining annual supply can support, the cap calculator overrides to a constrained maximum.

---

### Ensemble Combination

Final prediction = weighted average of Layer 1, 2, and 3 point estimates, post-processed by Layer 4:

```
prediction = clip(w1*OLS + w2*ARIMAX + w3*HMM_expected, max=cap_constraint)
```

Weights `w1`, `w2`, `w3` are determined by walk-forward validation MAE on held-out months.

---

## Political and Macroeconomic Features

### Rationale

The political party controlling the executive branch significantly affects:
- USCIS rulemaking (fee structures, processing priorities, DFF table activation)
- Immigration enforcement posture (affects new petition filing volume)
- Executive orders that can suspend or restrict immigrant visa issuances

### Features Encoded

| Feature | Encoding | Source |
|---|---|---|
| White House party | 0=D, 1=R | Manual CSV |
| Senate majority | 0=D, 1=R | Manual CSV |
| House majority | 0=D, 1=R | Manual CSV |
| Active restrictive EO | Binary | Manual CSV |
| Government shutdown active | Binary | Manual CSV |
| Unemployment rate | Float (%) | FRED (UNRATE) |
| GDP growth (QoQ) | Float (%) | FRED (A191RL1Q225SBEA) |
| Recession indicator | Binary (NBER dates) | Manual CSV |

### Known Limitations

- Political features have indirect, lagged effects; correlation does not imply causation
- A Republican administration does not always mean lower visa issuances (FY2017-2019 saw relatively normal EB issuances before COVID)
- Legislative changes (which require bipartisan action) are the primary lever for structural change; executive party alone is insufficient

---

## Evaluation Strategy

**Walk-forward validation** (time series cross-validation):
- Minimum training window: 60 months (5 years)
- For each held-out month `t`, train on all months < `t`, predict `t`
- Compute MAE (days), directional accuracy, retrogression F1-score

**Key metrics:**
- MAE in days (primary metric for advancement prediction)
- Directional accuracy: % of months where advance/retrogress direction was correctly predicted
- Retrogression F1-score: precision/recall on retrogression event detection
- Coverage probability: does the 90% prediction interval actually contain the true value 90% of the time?

---

## Structural Breaks

The following historical events require dummy variables or exclusion from training:

| Event | Period | Effect |
|---|---|---|
| COVID processing halt | Mar-Jun 2020 | Near-zero issuances; dates stalled |
| Trump immigrant visa ban (EO 10014) | Apr 2020-Feb 2021 | Suppressed consular processing |
| FY2022 extraordinary availability | Oct 2021-Sep 2022 | ~2x normal EB numbers; massive advancement then retrogression |
| DFF table introduction | Oct 2014 onward | Changed FAD behavior (became more conservative) |
| FY2005 visa recapture | FY2005 | One-time large influx of unused prior-year numbers |

---

## Disclaimer

Model predictions are probabilistic estimates based on historical patterns. They are not legal advice and should not be used as the sole basis for immigration planning decisions. Always consult a qualified immigration attorney.
