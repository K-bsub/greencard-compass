# GreenCard Compass

> *Your guide through the green card journey*

**[Open the website](https://k-bsub.github.io/greencard-compass/)**

GreenCard Compass shows the cutoff dates of the US Visa Bulletin: the latest month for every category and country, the history of each one, and when the cutoff may reach your priority date. It is free, with no account and no tracking.

## Status

- **Dates:** Final Action Dates since October 1991, and Dates for Filing since October 2015
- **Updates:** GitHub looks for a new bulletin every day, checks it, and publishes the site again
- **Predictor:** a range of months for your priority date. On past data its forecasts are better than assuming no change, but still about 10 months off one year ahead. Each month's forecasts are [saved](data/forecasts) to be checked later
- **Next:** see the [20-week plan](docs/plan-20-weeks.md)

## Supported Categories

**Employment-Based:** EB-1 (A/B/C), EB-2 (incl. NIW), EB-3 (Skilled/Professional/Other Workers), EB-4, EB-5

**Family-Based:** F1, F2A, F2B, F3, F4

**Countries:** India, China (mainland-born), Mexico, Philippines, Rest of World

## Data Sources

| Source | Data | Update Frequency |
|---|---|---|
| US Dept. of State, through [visa-bulletin-data](https://github.com/armanckeser/visa-bulletin-data) (CC0) | Visa Bulletins since October 2015 | Monthly |
| US Dept. of State, history tables | Final Action Dates from October 1991 | Imported once |
| USCIS, [filing charts](https://www.uscis.gov/green-card/green-card-processes-and-procedures/visa-availability-priority-dates/adjustment-of-status-filing-charts-from-the-visa-bulletin) | Which table USCIS accepts | Read every day |

The [method page](docs/methodology.md) says how the forecasts are made, and the site can say [how good they were](docs/wait-scores.md) on past data. A [scorecard](docs/scorecard.md) compares each month's forecasts with the real dates. They use past cutoff dates only: USCIS inventory, visa limits, economic and political data [didn't make them better](docs/model-scores.md). See [data sources](docs/data-sources.md).

## Project Structure

```
greencard-compass/
├── docs/           # Methodology, data sources, references, project plan
├── data/           # Raw and processed datasets
├── src/            # Python source code (pipeline, models, utilities)
├── analysis/       # Jupyter notebooks and model outputs
└── site/           # The website: plain HTML, CSS and JavaScript
```

## Quickstart (Local)

```bash
git clone https://github.com/K-bsub/greencard-compass.git
cd greencard-compass
git pull   # later on, to get new bulletins
pip install -r requirements-dev.txt
python -m pytest
python -m src.pipeline.export_site
python -m http.server 8020 --directory site   # then open http://localhost:8020
```

Some tests open the site in Google Chrome, which must be installed.

## License

MIT License - see [LICENSE](LICENSE)

## Disclaimer

GreenCard Compass is an independent research tool and is **not** affiliated with the US Department of State, USCIS, or any government agency. Nothing here is legal advice. Immigration timelines are subject to policy changes, retrogression, and other factors that cannot be fully anticipated. Always consult a qualified immigration attorney.
