# GreenCard Compass

> *Your guide through the green card journey*

GreenCard Compass predicts when a candidate's immigrant visa priority date will become current, using historical data from the US Department of State Visa Bulletin, USCIS administrative data, and political/macroeconomic context features.

## Live App

[greencard-compass.streamlit.app](https://greencard-compass.streamlit.app) *(coming soon)*

## Features

- **Priority date forecasting** - predict when your priority date becomes current across all EB and family-based categories
- **Retrogression risk scoring** - probability that dates will move backward next month
- **Confidence intervals** - honest uncertainty bounds, not just point estimates
- **Historical explorer** - visualize bulletin history back to FY1992 for any category/country combination
- **Political & macro context** - models incorporate party control, executive orders, and economic indicators

## Supported Categories

**Employment-Based:** EB-1 (A/B/C), EB-2 (incl. NIW), EB-3 (Skilled/Professional/Other Workers), EB-4, EB-5

**Family-Based:** F1, F2A, F2B, F3, F4

**Countries:** India, China (mainland-born), Mexico, Philippines, Rest of World

## Data Sources

| Source | Data | Update Frequency |
|---|---|---|
| US Dept. of State | Monthly Visa Bulletins (FY1992-present) | Monthly |
| USCIS | I-485 Pending Inventory by category/country | Quarterly |
| DOS Annual Visa Report | Actual immigrant visa issuances by FY | Annual |
| FRED (Federal Reserve) | Unemployment rate, GDP growth | Monthly/Quarterly |
| Manual CSV | Party control, executive orders, shutdowns | As needed |

## Project Structure

```
greencard-compass/
├── docs/           # Methodology, data sources, references, project plan
├── data/           # Raw and processed datasets
├── src/            # Python source code (pipeline, models, utilities)
├── analysis/       # Jupyter notebooks and model outputs
└── app/            # Streamlit application
```

## Quickstart (Local)

```bash
git clone https://github.com/K-bsub/greencard-compass.git
cd greencard-compass
pip install -r requirements-dev.txt
python -m pytest
streamlit run app/streamlit_app.py
```

## Roadmap

- [x] Project setup and documentation
- [ ] v0.1 - Historical data pipeline + baseline OLS model
- [ ] v0.2 - ARIMAX, HMM, political/macro features, retrogression risk
- [ ] v1.0 - Full app, GitHub Actions auto-update, public deployment

## License

MIT License - see [LICENSE](LICENSE)

## Disclaimer

GreenCard Compass is an independent research tool and is **not** affiliated with the US Department of State, USCIS, or any government agency. Predictions are probabilistic estimates based on historical patterns and should not be construed as legal advice. Immigration timelines are subject to policy changes, retrogression, and other factors that cannot be fully anticipated. Always consult a qualified immigration attorney.
