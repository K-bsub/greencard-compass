"""
GreenCard Compass -- Main Streamlit Application Entry Point
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st

from app.data_loader import TIMESERIES_PATH, load_timeseries

st.set_page_config(
    page_title="GreenCard Compass",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🧭 GreenCard Compass")
st.subheader("Data-driven insights for your green card journey")

# ---------------------------------------------------------------------------
# Data status banner
# ---------------------------------------------------------------------------

df = load_timeseries()

if df is None:
    st.error(
        "**Dataset not found.** "
        "Run the data pipeline to download and parse visa bulletin data:\n\n"
        "```bash\n"
        "# Scrape HTML bulletins (FY2015–present, ~10–15 min):\n"
        "python -m src.pipeline.build_dataset --html-only\n\n"
        "# Or full pipeline including pre-2015 PDFs (requires manual PDF download):\n"
        "python -m src.pipeline.build_dataset\n"
        "```"
    )
else:
    last_year = int(df["bulletin_year"].max())
    last_month = int(df.loc[df["bulletin_year"] == last_year, "bulletin_month"].max())
    n_rows = len(df)
    st.success(
        f"✅ Dataset loaded: **{n_rows:,} rows** across "
        f"**{df['category'].nunique()} categories** and "
        f"**{df['chargeability'].nunique()} countries** — "
        f"most recent bulletin: **{last_month:02d}/{last_year}**"
    )

st.divider()

# ---------------------------------------------------------------------------
# About
# ---------------------------------------------------------------------------

st.markdown("""
**GreenCard Compass** is an open-source tool for predicting when your
immigrant visa priority date will become current, using historical data from
the US Department of State Visa Bulletin (FY1992–present).

### How to use this app

Use the **sidebar** to navigate between pages:

| Page | Description |
|---|---|
| 📈 **Historical Trends** | Explore priority date history for any category and country |
| 🧭 **Priority Date Predictor** | Enter your priority date and get a personalised forecast |

### How the data is collected

Priority date data is scraped from the official
[US Department of State Visa Bulletin](https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html)
each time the pipeline runs. Bulletins since FY2015 are parsed from HTML;
earlier bulletins require pre-downloaded PDFs.

### Methodology (v0.1 — Baseline)

Forecasts use a **rolling OLS regression** fit on the most recent 36 months
of priority date history for each category/country combination.
The model estimates the trend rate (days of advancement per calendar month)
and extrapolates forward with a 90% confidence interval.

More sophisticated models (ARIMAX, Hidden Markov, ensemble) are planned
for future releases.
""")

st.divider()
st.warning(
    "**Disclaimer:** GreenCard Compass is an independent research tool and is "
    "not affiliated with the US Department of State, USCIS, or any government "
    "agency. Predictions are probabilistic estimates based on historical patterns "
    "and should **not** be construed as legal advice. Always consult a qualified "
    "immigration attorney.",
    icon="⚠️",
)
