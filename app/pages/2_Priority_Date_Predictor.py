"""
Priority Date Predictor page

Users input their visa category, country of chargeability, and their own
priority date. The app shows:
  - The current (most recent bulletin) priority date cutoff
  - How far behind the cutoff the user's date is
  - Forecast of when the priority date is expected to reach the user's date
  - A chart of the forecast with confidence band
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data_loader import (
    CATEGORY_LABELS,
    CHARGEABILITY_LABELS,
    TABLE_TYPE_LABELS,
    get_series,
    in_latest_bulletin,
    load_models,
    load_timeseries,
)

st.set_page_config(
    page_title="Priority Date Predictor – GreenCard Compass",
    page_icon="🧭",
    layout="wide",
)

st.title("🧭 Priority Date Predictor")
st.caption(
    "Enter your priority date to get a data-driven estimate of when you may "
    "be able to file or receive your immigrant visa."
)

st.warning(
    "⚠️ **Disclaimer:** Predictions are probabilistic estimates based on "
    "historical patterns and are NOT legal advice. Immigration timelines can "
    "change dramatically due to policy shifts, annual cap resets, and other "
    "factors. Always consult a qualified immigration attorney.",
    icon="⚠️",
)

# ---------------------------------------------------------------------------
# Load data & models
# ---------------------------------------------------------------------------

df = load_timeseries()

if df is None:
    st.error(
        "**No data found.** "
        "Run the data pipeline first:\n\n"
        "```bash\npython -m src.pipeline.load_bulletins --accept-changes\n```"
    )
    st.stop()

if df.empty:
    st.warning("Dataset is empty. The pipeline may have failed to collect data.")
    st.stop()

df = in_latest_bulletin(df)
models = load_models()

# ---------------------------------------------------------------------------
# Input form
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Your details")

    available_table_types = sorted(df["table_type"].unique())
    table_type = st.selectbox(
        "Table type",
        options=available_table_types,
        format_func=lambda x: TABLE_TYPE_LABELS.get(x, x),
        index=available_table_types.index("FAD"),
        help=(
            "Use **Final Action Dates (FAD)** to know when you can receive "
            "your immigrant visa or LPR status. "
            "**Dates for Filing (DFF)** apply when USCIS allows early I-485 filing."
        ),
    )

    available_categories = sorted(df["category"].unique())
    category = st.selectbox(
        "Preference category",
        options=available_categories,
        format_func=lambda x: CATEGORY_LABELS.get(x, x),
        index=available_categories.index("EB2") if "EB2" in available_categories else 0,
    )

    available_countries = sorted(df["chargeability"].unique())
    chargeability = st.selectbox(
        "Country of chargeability",
        options=available_countries,
        format_func=lambda x: CHARGEABILITY_LABELS.get(x, x),
        index=available_countries.index("IND") if "IND" in available_countries else 0,
        help=(
            "Usually your country of birth (not citizenship). "
            "Select **All Countries (Rest of World)** if your birth country "
            "is not listed separately."
        ),
    )

    st.divider()
    st.subheader("Your priority date")
    user_priority_date = st.date_input(
        "Priority date",
        value=date(2015, 1, 1),
        min_value=date(1992, 1, 1),
        max_value=date.today(),
        help=(
            "Your priority date is on your I-140 approval notice (for EB categories) "
            "or the date your immigrant visa petition was filed."
        ),
    )

    forecast_horizon = st.slider(
        "Forecast horizon (months)",
        min_value=12,
        max_value=60,
        value=36,
        step=6,
    )

# ---------------------------------------------------------------------------
# Current cutoff
# ---------------------------------------------------------------------------

series = get_series(df, table_type, category, chargeability)

if series.empty:
    st.warning(
        f"No historical data for **{category}** / **{chargeability}** / **{table_type}**. "
        "Try a different combination."
    )
    st.stop()

latest = series.iloc[-1]
latest_bulletin = f"{int(latest['bulletin_month']):02d}/{int(latest['bulletin_year'])}"

if latest["is_current"]:
    current_cutoff_str = "**Current** ✅ (no backlog — all dates are current)"
    is_already_current = True
elif latest["is_unavailable"]:
    current_cutoff_str = "**Unavailable** — no visas being issued in this category"
    is_already_current = False
else:
    current_cutoff = latest["priority_date"]
    current_cutoff_str = (
        f"**{current_cutoff.strftime('%B %d, %Y') if current_cutoff else 'Unknown'}**"
    )
    is_already_current = current_cutoff is not None and user_priority_date <= current_cutoff

# ---------------------------------------------------------------------------
# Status summary
# ---------------------------------------------------------------------------

col_a, col_b, col_c = st.columns(3)

col_a.metric(
    "Current cutoff date",
    latest["priority_date"].strftime("%d %b %Y") if latest["priority_date"] else (
        "Current" if latest["is_current"] else "Unavailable"
    ),
    delta=f"as of bulletin {latest_bulletin}",
)

if latest["priority_date"] and not latest["is_current"]:
    days_behind = (user_priority_date - latest["priority_date"]).days
    col_b.metric(
        "Your priority date",
        user_priority_date.strftime("%d %b %Y"),
        delta=f"{days_behind:+,} days from cutoff",
        delta_color="inverse",
    )
else:
    col_b.metric("Your priority date", user_priority_date.strftime("%d %b %Y"))

# ---------------------------------------------------------------------------
# Already current?
# ---------------------------------------------------------------------------

if latest["is_current"] or (
    latest["priority_date"] is not None and user_priority_date <= latest["priority_date"]
):
    st.success(
        "🎉 **Your priority date is already current** (or the category is Current for all). "
        "You may be eligible to file or receive your immigrant visa now — "
        "please verify with your attorney and the latest visa bulletin."
    )
    st.stop()

if latest["is_unavailable"]:
    st.error(
        "This category is currently **Unavailable** — no visas are being issued. "
        "A forecast cannot be reliably produced. Check back when the category reopens."
    )
    st.stop()

# ---------------------------------------------------------------------------
# Forecast
# ---------------------------------------------------------------------------

model_key = (table_type, category, chargeability)
model = models.get(model_key)

if model is None or model._result is None:
    st.info(
        "Not enough historical data to fit a forecast model for this combination. "
        "At least 4 months of finite priority date data are required."
    )
    st.stop()

forecast_df = model.predict(n_months=forecast_horizon)

if forecast_df.empty:
    st.info("Forecast could not be generated for this series.")
    st.stop()

# Find estimated month when priority date reaches user's date
est_month: int | None = None
est_date_label = "Beyond forecast horizon"

for _, row in forecast_df.iterrows():
    if row["predicted_date"] is not None and row["predicted_date"] >= user_priority_date:
        est_month = int(
            (row["forecast_year"] - latest["bulletin_year"]) * 12
            + (row["forecast_month"] - latest["bulletin_month"])
        )
        est_date_label = f"~{row['forecast_month']:02d}/{row['forecast_year']}"
        break

col_c.metric(
    "Estimated current date",
    est_date_label,
    delta=f"in ~{est_month} months" if est_month else "beyond horizon",
)

if est_month is not None:
    st.info(
        f"Based on the rolling OLS trend (slope: **{model.slope:+.1f} days/month**), "
        f"your priority date of **{user_priority_date.strftime('%B %d, %Y')}** "
        f"is estimated to become current around **{est_date_label}** "
        f"(approximately **{est_month} months** from now). "
        f"This is a point estimate with significant uncertainty — see the chart below."
    )
else:
    st.warning(
        f"The current trend does not reach your priority date within the "
        f"{forecast_horizon}-month forecast horizon. "
        f"Try increasing the forecast horizon or check if the category has retrogressed."
    )

# ---------------------------------------------------------------------------
# Forecast chart
# ---------------------------------------------------------------------------

st.subheader("Forecast Chart")

forecast_df["forecast_date"] = pd.to_datetime(
    dict(year=forecast_df["forecast_year"], month=forecast_df["forecast_month"], day=1)
)
forecast_df["predicted_date_ts"] = pd.to_datetime(forecast_df["predicted_date"], errors="coerce")
forecast_df["ci_lower_ts"] = pd.to_datetime(forecast_df["ci_lower"], errors="coerce")
forecast_df["ci_upper_ts"] = pd.to_datetime(forecast_df["ci_upper"], errors="coerce")

# Historical series
series_copy = series.copy()
series_copy["bulletin_date"] = pd.to_datetime(
    dict(year=series_copy["bulletin_year"], month=series_copy["bulletin_month"], day=1)
)
series_copy["priority_date_ts"] = pd.to_datetime(series_copy["priority_date"], errors="coerce")
valid_series = series_copy[series_copy["priority_date_ts"].notna()].tail(48)  # last 4 years

fig = go.Figure()

# Historical line
fig.add_trace(
    go.Scatter(
        x=valid_series["bulletin_date"],
        y=valid_series["priority_date_ts"],
        mode="lines+markers",
        name="Historical priority date",
        line=dict(color="#1f77b4", width=2),
        marker=dict(size=4),
        hovertemplate="Bulletin: %{x|%b %Y}<br>Priority date: %{y|%d %b %Y}<extra></extra>",
    )
)

# CI band
ci_valid = forecast_df[forecast_df["ci_lower_ts"].notna() & forecast_df["ci_upper_ts"].notna()]
if not ci_valid.empty:
    fig.add_trace(
        go.Scatter(
            x=pd.concat([ci_valid["forecast_date"], ci_valid["forecast_date"].iloc[::-1]]),
            y=pd.concat([ci_valid["ci_upper_ts"], ci_valid["ci_lower_ts"].iloc[::-1]]),
            fill="toself",
            fillcolor="rgba(255,165,0,0.15)",
            line=dict(color="rgba(0,0,0,0)"),
            name="90% confidence band",
            hoverinfo="skip",
        )
    )

# Forecast line
pred_valid = forecast_df[forecast_df["predicted_date_ts"].notna()]
if not pred_valid.empty:
    fig.add_trace(
        go.Scatter(
            x=pred_valid["forecast_date"],
            y=pred_valid["predicted_date_ts"],
            mode="lines",
            name="OLS forecast",
            line=dict(color="orange", width=2, dash="dash"),
            hovertemplate="Forecast: %{x|%b %Y}<br>Predicted cutoff: %{y|%d %b %Y}<extra></extra>",
        )
    )

# User's priority date horizontal line
user_ts = pd.Timestamp(user_priority_date)
fig.add_hline(
    y=user_ts.value / 1e6,  # plotly needs epoch ms for date axis
    line_color="#d62728",
    line_width=2,
    line_dash="dot",
    annotation_text=f"Your priority date: {user_priority_date.strftime('%d %b %Y')}",
    annotation_position="bottom right",
)

fig.update_layout(
    xaxis_title="Bulletin month",
    yaxis_title="Priority date cutoff",
    hovermode="x unified",
    legend=dict(orientation="h", y=-0.25),
    height=450,
    margin=dict(l=0, r=0, t=10, b=0),
)
fig.update_yaxes(tickformat="%b %Y")

st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------------------------
# Model details
# ---------------------------------------------------------------------------

with st.expander("Model details"):
    st.write(
        f"**Model:** Rolling OLS (window = {model.window} months, "
        f"horizon = {forecast_horizon} months)"
    )
    st.write(f"**Slope:** {model.slope:+.2f} days/month")
    st.write(f"**R²:** {model.r_squared:.4f}")
    st.write(
        "The model fits `priority_date = α + β·t + γ·fiscal_month` on the "
        f"most recent {model.window} months of data with a finite priority date, "
        "then extrapolates the trend forward."
    )
    st.write(
        "**Limitations:** The OLS baseline cannot predict retrogression events "
        "or structural breaks (policy changes, annual cap resets). "
        "The 90% confidence band reflects statistical uncertainty in the trend "
        "fit but does not capture policy risk."
    )
