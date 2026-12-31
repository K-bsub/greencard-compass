"""
Historical Trends page

Lets users explore the full visa bulletin history for any
category / chargeability / table-type combination.

Charts:
  1. Priority date over time (with OLS trend line)
  2. Monthly advancement (delta_days) bar chart
"""

import sys
from pathlib import Path

# Allow imports from the repo root
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data_loader import (
    CATEGORY_LABELS,
    CHARGEABILITY_LABELS,
    TABLE_TYPE_LABELS,
    get_series,
    load_models,
    load_timeseries,
)

st.set_page_config(
    page_title="Historical Trends – GreenCard Compass",
    page_icon="📈",
    layout="wide",
)

st.title("📈 Historical Priority Date Trends")
st.caption(
    "Explore how employment-based and family-based visa priority dates have "
    "moved: Final Action Dates since October 1991, Dates for Filing since October 2015."
)

# ---------------------------------------------------------------------------
# Load data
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

# ---------------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Filters")

    available_table_types = sorted(df["table_type"].unique())
    table_type = st.selectbox(
        "Table type",
        options=available_table_types,
        format_func=lambda x: TABLE_TYPE_LABELS.get(x, x),
        index=available_table_types.index("FAD"),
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
    )

    show_trend = st.checkbox("Show OLS trend line", value=True)
    show_ci = st.checkbox("Show 90% confidence band", value=True)

    st.divider()
    st.caption(
        "**Tip:** Negative delta_days (red bars) indicate retrogression — "
        "the priority date moved *backward*."
    )

# ---------------------------------------------------------------------------
# Filter to selected series
# ---------------------------------------------------------------------------

series = get_series(df, table_type, category, chargeability)

if series.empty:
    st.warning(
        f"No data found for **{category}** / **{chargeability}** / **{table_type}**. "
        "Try a different combination."
    )
    st.stop()

# Build a display date column: show 'Current' / 'Unavail.' for special values
series = series.copy()
series["display_date"] = series.apply(
    lambda r: (
        "Current" if r["is_current"]
        else ("Unavailable" if r["is_unavailable"] else str(r["priority_date"]))
    ),
    axis=1,
)
series["bulletin_date"] = pd.to_datetime(
    dict(year=series["bulletin_year"], month=series["bulletin_month"], day=1)
)

# For charting: convert priority_date to numeric (Unavailable → NaN)
series["priority_date_ts"] = pd.to_datetime(series["priority_date"], errors="coerce")

# ---------------------------------------------------------------------------
# Forecast / trend line
# ---------------------------------------------------------------------------

models = load_models() if show_trend else {}
model_key = (table_type, category, chargeability)
model = models.get(model_key)
forecast_df: pd.DataFrame = pd.DataFrame()

if model is not None and model._result is not None:
    forecast_df = model.predict(n_months=24)
    if not forecast_df.empty:
        forecast_df["forecast_date"] = pd.to_datetime(
            dict(
                year=forecast_df["forecast_year"],
                month=forecast_df["forecast_month"],
                day=1,
            )
        )
        forecast_df["predicted_date_ts"] = pd.to_datetime(
            forecast_df["predicted_date"], errors="coerce"
        )
        forecast_df["ci_lower_ts"] = pd.to_datetime(
            forecast_df["ci_lower"], errors="coerce"
        )
        forecast_df["ci_upper_ts"] = pd.to_datetime(
            forecast_df["ci_upper"], errors="coerce"
        )

# ---------------------------------------------------------------------------
# Chart 1: Priority date over time
# ---------------------------------------------------------------------------

st.subheader(
    f"{CATEGORY_LABELS.get(category, category)} — "
    f"{CHARGEABILITY_LABELS.get(chargeability, chargeability)}"
)
st.caption(
    f"{TABLE_TYPE_LABELS.get(table_type, table_type)}. The line breaks in months without a cutoff date: "
    "the category was Current or Unavailable."
)

fig1 = go.Figure()

# Months without a date stay in, so the line breaks there instead of drawing movement that never happened
fig1.add_trace(
    go.Scatter(
        x=series["bulletin_date"],
        y=series["priority_date_ts"],
        mode="lines+markers",
        name="Priority date (historical)",
        line=dict(color="#1f77b4", width=2),
        marker=dict(size=4),
        hovertemplate=(
            "Bulletin: %{x|%b %Y}<br>"
            "Priority date: %{y|%d %b %Y}<extra></extra>"
        ),
    )
)

# Forecast
if not forecast_df.empty:
    # CI band
    if show_ci:
        ci_valid = forecast_df[
            forecast_df["ci_lower_ts"].notna() & forecast_df["ci_upper_ts"].notna()
        ]
        if not ci_valid.empty:
            fig1.add_trace(
                go.Scatter(
                    x=pd.concat(
                        [ci_valid["forecast_date"], ci_valid["forecast_date"].iloc[::-1]]
                    ),
                    y=pd.concat(
                        [ci_valid["ci_upper_ts"], ci_valid["ci_lower_ts"].iloc[::-1]]
                    ),
                    fill="toself",
                    fillcolor="rgba(255,165,0,0.15)",
                    line=dict(color="rgba(255,255,255,0)"),
                    name="90% CI",
                    hoverinfo="skip",
                )
            )

    # Forecast line
    pred_valid = forecast_df[forecast_df["predicted_date_ts"].notna()]
    if not pred_valid.empty:
        fig1.add_trace(
            go.Scatter(
                x=pred_valid["forecast_date"],
                y=pred_valid["predicted_date_ts"],
                mode="lines",
                name="OLS forecast",
                line=dict(color="orange", width=2, dash="dash"),
                hovertemplate=(
                    "Forecast month: %{x|%b %Y}<br>"
                    "Predicted priority date: %{y|%d %b %Y}<extra></extra>"
                ),
            )
        )

fig1.update_layout(
    xaxis_title="Bulletin month",
    yaxis_title="Priority date cutoff",
    hovermode="x unified",
    legend=dict(orientation="h", y=-0.2),
    height=420,
    margin=dict(l=0, r=0, t=20, b=0),
)
fig1.update_yaxes(tickformat="%b %Y")

st.plotly_chart(fig1, use_container_width=True)

# ---------------------------------------------------------------------------
# Chart 2: Monthly advancement (delta_days)
# ---------------------------------------------------------------------------

st.subheader("Monthly Advancement (days)")

delta_series = series[series["delta_days"].notna()].copy()

if delta_series.empty:
    st.info("No delta_days data available (need at least two consecutive months).")
else:
    delta_series["delta_days"] = delta_series["delta_days"].astype(float)
    colors = [
        "#d62728" if d < 0 else "#2ca02c"
        for d in delta_series["delta_days"]
    ]

    fig2 = go.Figure(
        go.Bar(
            x=delta_series["bulletin_date"],
            y=delta_series["delta_days"],
            marker_color=colors,
            hovertemplate=(
                "Bulletin: %{x|%b %Y}<br>"
                "Advancement: %{y:+.0f} days<extra></extra>"
            ),
        )
    )
    fig2.add_hline(y=0, line_color="black", line_width=1)
    fig2.update_layout(
        xaxis_title="Bulletin month",
        yaxis_title="Days advanced (negative = retrogression)",
        height=300,
        margin=dict(l=0, r=0, t=10, b=0),
    )
    st.plotly_chart(fig2, use_container_width=True)

# ---------------------------------------------------------------------------
# Summary stats
# ---------------------------------------------------------------------------

with st.expander("Summary statistics"):
    valid_delta = delta_series["delta_days"] if not delta_series.empty else pd.Series(dtype=float)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Avg advancement/month",
        f"{valid_delta.mean():.0f} days" if not valid_delta.empty else "—",
    )
    col2.metric(
        "Retrogressions",
        f"{(valid_delta < 0).sum()} months" if not valid_delta.empty else "—",
    )
    col3.metric(
        "Fastest advance",
        f"{valid_delta.max():.0f} days" if not valid_delta.empty else "—",
    )
    col4.metric(
        "Worst retrogression",
        f"{valid_delta.min():.0f} days" if not valid_delta.empty else "—",
    )

    if model and model.slope is not None:
        st.write(
            f"**OLS slope (rolling {model.window}-month window):** "
            f"{model.slope:+.1f} days/month  |  "
            f"R² = {model.r_squared:.3f}"
        )

# ---------------------------------------------------------------------------
# Raw data table
# ---------------------------------------------------------------------------

with st.expander("Raw data"):
    display_cols = [
        "bulletin_year", "bulletin_month", "display_date", "delta_days"
    ]
    st.dataframe(
        series[[c for c in display_cols if c in series.columns]],
        use_container_width=True,
        height=300,
    )
