"""
GreenCard Compass -- Main Streamlit Application Entry Point
"""

import streamlit as st

st.set_page_config(
    page_title="GreenCard Compass",
    page_icon="compass",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("GreenCard Compass")
st.subheader("Your guide through the green card journey")

st.markdown("""
Welcome to **GreenCard Compass** -- an open-source tool for predicting when your
immigrant visa priority date will become current, based on historical data from
the US Department of State Visa Bulletin.

---

### Status: Under Development

Use the sidebar to navigate between pages as they become available.

**Planned pages:**
- **Priority Date Predictor** -- enter your details, get a forecast
- **Historical Trends** -- explore the full bulletin history back to FY1992
- **Retrogression Risk** -- current risk scores by category and country
- **Methodology** -- how the models work

---
""")

st.info(
    "Disclaimer: GreenCard Compass is an independent research tool and is not "
    "affiliated with the US Department of State, USCIS, or any government agency. "
    "Predictions are probabilistic estimates based on historical patterns and should "
    "not be construed as legal advice. Always consult a qualified immigration attorney.",
)
