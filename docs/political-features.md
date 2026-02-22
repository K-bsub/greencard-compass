# Political and Macroeconomic Features: GreenCard Compass

**Last Updated:** February 2026

---

## Rationale

The US immigrant visa system is deeply intertwined with political context. The following mechanisms create measurable relationships between political variables and Visa Bulletin movement:

### Executive Branch (White House Party)
- **USCIS rulemaking:** The USCIS Director is a political appointee. Republican administrations have historically favored stricter enforcement and processing standards; Democratic administrations have generally favored expanding legal immigration access.
- **"Dates for Filing" table activation:** USCIS decides each month whether to accept applications under the more permissive DFF table. This discretionary decision has correlations with administration posture.
- **Fee rules:** USCIS operating budget depends on application fees. Fee rule changes (which require rulemaking) affect filing volumes, which affect demand.
- **Executive Orders:** Orders like EO 10014 (Trump, April 2020) suspended immigrant visa issuances at US consulates, causing near-zero FAD advancement for ~10 months.

### Legislative Branch (Congressional Majority)
- **Per-country cap legislation:** Bills like HR 1044 / S 386 (Fairness for High-Skilled Immigrants Act) would eliminate per-country caps and dramatically shift backlogs. These bills require Congressional action.
- **Visa recapture legislation:** One-time influxes of unused prior-year numbers (e.g., FY2005) result from Congressional action.
- **Annual appropriations:** Government shutdowns cause USCIS processing delays (USCIS is fee-funded so less affected than other agencies, but consular operations at DOS are appropriations-funded).

### Macroeconomic Context
- **Unemployment rate:** Low unemployment -> high employer demand -> more PERM filings -> larger backlog pipeline. High unemployment -> employers reduce foreign national hiring -> fewer new petitions.
- **GDP growth:** Proxy for corporate expansion, which drives EB-2/EB-3 petition volumes.
- **Recession:** During recessions, new petition filing volumes typically decrease, which can slow backlog growth.

---

## Feature Encoding

### Political Context CSV Schema

File: `data/raw/political_context/political_context.csv`

```
year,month,president,wh_party,senate_majority,house_majority,
active_immigration_eo,eo_restrictive,gov_shutdown,notes
```

**`wh_party`**: `D` (Democratic) or `R` (Republican)
**`senate_majority`**: `D` or `R` (Independent caucuses coded by caucus alignment)
**`house_majority`**: `D` or `R`
**`eo_restrictive`**: `True` if an executive order restricting immigrant visa issuances is currently in effect
**`gov_shutdown`**: `True` if the federal government is in a shutdown

### Key Historical Events to Encode

| Period | Event | `eo_restrictive` | Notes |
|---|---|---|---|
| Apr 1994 | EO 12919 (Clinton) | False | Economic emergency powers; not immigration-specific |
| Sep 2001 | Post-9/11 USCIS reorganization | False | Structural; not an EO suspension |
| Jan 2017 | EO 13769 (Trump travel ban 1.0) | True | Affected some immigrant categories |
| Jun 2017 | EO 13780 (Travel ban 2.0) | True | Revised ban |
| Apr 2020 | EO 10014 (immigrant visa suspension) | True | Suspended most immigrant visas at consulates |
| Feb 2021 | Biden EO revoking 10014 | False | Lifted suspension |
| Jan 2025 | Trump EOs (2nd term) | True | Various; update as enacted |

---

## FRED Series Reference

| Series ID | Description | Frequency | Lag Used |
|---|---|---|---|
| UNRATE | Civilian unemployment rate (%) | Monthly | 1 month |
| A191RL1Q225SBEA | Real GDP growth rate, QoQ (%) | Quarterly | 1 quarter |
| USREC | NBER recession indicator (0/1) | Monthly | 0 (concurrent) |

FRED API documentation: https://fred.stlouisfed.org/docs/api/fred/

---

## Limitations and Caveats

1. **Indirect effects:** Political variables affect the visa bulletin through mechanisms (rulemaking, enforcement, employer behavior) that have significant lags (months to years). The relationship is not instantaneous.
2. **Multicollinearity:** Party control of White House and Congress are correlated. VIF analysis should be run before inclusion in regression models.
3. **Small sample of administrations:** From 1992-2026, there have been only 6 presidential administrations. Statistical power for party-based effects is limited.
4. **Confounding:** Major events (COVID, 9/11, financial crisis) correlate with both political context and visa bulletin behavior, making causal attribution difficult.
5. **Not a political statement:** The inclusion of political features is a statistical modeling choice. Historical correlations do not imply that either party's policies are correct or preferable.
