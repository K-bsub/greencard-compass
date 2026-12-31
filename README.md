# GreenCard Compass

> *Your guide through the green card journey*

**[Open the website](https://k-bsub.github.io/greencard-compass/)**

GreenCard Compass shows the cutoff dates of the US Visa Bulletin: the latest month for every category and country, and the history of each one. It is free, with no account and no tracking.

## Status

- **Dates:** Final Action Dates since October 1991, and Dates for Filing since October 2015
- **Updates:** GitHub looks for a new bulletin every day, checks it, and publishes the site again
- **Predictor:** not on the site yet. The first model was less accurate than assuming no change. The [20-week plan](docs/plan-20-weeks.md) says how a better one will be built and tested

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

The site can say [how good its forecasts were](docs/wait-scores.md) on past data. They may later use USCIS inventory, visa limits and economic data. See [data sources](docs/data-sources.md).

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
