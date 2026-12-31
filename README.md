# GreenCard Compass

> *Your guide through the green card journey*

GreenCard Compass predicts when a candidate's immigrant visa priority date will become current, using historical data from the US Department of State Visa Bulletin, USCIS administrative data, and political/macroeconomic context features.

## Live App

[greencard-compass.streamlit.app](https://greencard-compass.streamlit.app) *(coming soon)*

## Status

A new version, a public website that updates itself, is being built. See the
[20-week plan](docs/plan-20-weeks.md). The data already updates itself every day on GitHub. The app here works on your own computer:

- **Historical trends:** Final Action Dates since October 1991, and Dates for Filing since October 2015
- **Predictor:** a simple trend line. In tests it was less accurate than assuming no change, so don't rely on it yet

## Supported Categories

**Employment-Based:** EB-1 (A/B/C), EB-2 (incl. NIW), EB-3 (Skilled/Professional/Other Workers), EB-4, EB-5

**Family-Based:** F1, F2A, F2B, F3, F4

**Countries:** India, China (mainland-born), Mexico, Philippines, Rest of World

## Data Sources

| Source | Data | Update Frequency |
|---|---|---|
| US Dept. of State, through [visa-bulletin-data](https://github.com/armanckeser/visa-bulletin-data) (CC0) | Visa Bulletins since October 2015 | Monthly |
| US Dept. of State, history tables | Final Action Dates from October 1991 | Imported once |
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
├── site/           # The new website
└── app/            # Streamlit application, until the website replaces it
```

## Quickstart (Local)

```bash
git clone https://github.com/K-bsub/greencard-compass.git
cd greencard-compass
git pull   # later on, to get new bulletins
pip install -r requirements-dev.txt
python -m pytest
streamlit run app/streamlit_app.py
```

The new website, at http://localhost:8020:

```bash
python -m src.pipeline.export_site
python -m http.server 8020 --directory site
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
