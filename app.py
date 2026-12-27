"""ZIPPTO OWL: Night Delivery Intelligence dashboard."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from src.dashboard_data import build_dashboard_data
from src.dashboard_filters import apply_filters
from src.ask_data import SUGGESTED_QUESTIONS, answer_question
from src.forecasting import forecast_night_demand
from src.data_loader import download_public_dataset
from src.unit_economics import LAUNCH

st.set_page_config(page_title="ZIPPTO OWL | Night Delivery Intelligence", page_icon="🦉", layout="wide", initial_sidebar_state="expanded")

COLORS = {"ink": "#17233C", "muted": "#64748B", "night": "#635BFF", "day": "#13B8A6", "amber": "#F6A609", "red": "#E66A6A", "paper": "#F5F7FB"}
DEFAULT_ARCHIVE = Path("data/raw/zippto_night_owl_v1.1.zip")


@st.cache_data(show_spinner=False, max_entries=2)
def cached_dashboard_data(zip_bytes: bytes) -> dict:
    return build_dashboard_data(zip_bytes)


@st.cache_data(show_spinner=False, ttl=3600)
def cached_public_dataset() -> bytes:
    return download_public_dataset()


def currency(value: float) -> str:
    return f"₹{value:,.0f}"


def compact_currency(value: float) -> str:
    """Format large dashboard totals in Indian numbering units to avoid clipping."""
    magnitude = abs(value)
    if magnitude >= 10_000_000:
        return f"₹{value / 10_000_000:,.2f} Cr"
    if magnitude >= 100_000:
        return f"₹{value / 100_000:,.2f} L"
    return currency(value)


def money_axis(fig):
    fig.update_yaxes(tickprefix="₹", separatethousands=True)
    return fig


def show_empty(message="No delivered orders match these filters."):
    st.info(message)


def show_overview(orders):
    st.subheader("Executive overview")
    if orders.empty:
        show_empty()
        return
    customers = orders.groupby("customer_id").size()
    repeat_rate = customers.ge(2).mean() * 100
    night_share = orders["is_night"].mean() * 100
    on_time = orders["delivered_minutes"].le(orders["promised_minutes"]).mean() * 100
    kpis = [
        ("Delivered orders", f"{len(orders):,}"),
        ("Net GMV", compact_currency(orders["net_gmv"].sum())),
        ("Average order value", currency(orders["gmv"].mean())),
        ("Contribution margin", compact_currency(orders["contribution_margin"].sum())),
        ("Night order share", f"{night_share:.1f}%"),
        ("Repeat customer rate", f"{repeat_rate:.1f}%"),
        ("On-time delivery", f"{on_time:.1f}%"),
    ]
    for start in range(0, len(kpis), 4):
        cols = st.columns(4)
        for col, (label, value) in zip(cols, kpis[start:start + 4]):
            with col:
                st.metric(label, value)
    st.caption("Contribution margin uses the supplied 22% goods margin, delivery fees, refunds, rider and packaging costs. Night store operating costs are included after the 28 Sep launch date; pre-launch rows do not incur those launch-specific fixed costs.")
    left, right = st.columns([1.45, 1])
    daily = orders.groupby(["order_date", "day_night"], as_index=False).agg(orders=("order_id", "size"))
    with left:
        fig = px.area(daily, x="order_date", y="orders", color="day_night", color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]}, title="Delivered order trend")
        st.plotly_chart(fig, width="stretch")
    with right:
        mix = orders.groupby("day_night", as_index=False).agg(orders=("order_id", "size"), net_gmv=("net_gmv", "sum"))
        fig = px.bar(mix, x="day_night", y="orders", color="day_night", color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]}, title="Night and day order mix", text_auto=",.0f")
        fig.update_layout(showlegend=False)
        st.plotly_chart(fig, width="stretch")


def show_day_night(orders):
    st.subheader("Night versus day")
    if orders.empty:
        show_empty()
        return
    summary = orders.groupby("day_night", as_index=False).agg(
        delivered_orders=("order_id", "size"),
        gross_gmv=("gmv", "sum"), net_gmv=("net_gmv", "sum"),
        aov=("gmv", "mean"), cm_per_order=("contribution_margin", "mean"),
        on_time_pct=("delivered_minutes", lambda s: s.le(orders.loc[s.index, "promised_minutes"]).mean() * 100),
    )
    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(summary, x="day_night", y="delivered_orders", color="day_night", color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]}, title="Delivered orders", text_auto=",.0f")
        st.plotly_chart(fig, width="stretch")
    with c2:
        fig = px.bar(summary, x="day_night", y="aov", color="day_night", color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]}, title="Average order value", text_auto=".2f")
        money_axis(fig)
        st.plotly_chart(fig, width="stretch")
    st.dataframe(summary.rename(columns={"day_night": "Daypart", "delivered_orders": "Orders", "gross_gmv": "GMV (₹)", "net_gmv": "Net GMV (₹)", "aov": "AOV (₹)", "cm_per_order": "CM / order (₹)", "on_time_pct": "On-time %"}).round(2), width="stretch", hide_index=True)


def show_city(orders):
    st.subheader("City profitability")
    if orders.empty:
        show_empty()
        return
    city = orders.groupby(["city", "day_night"], as_index=False).agg(
        orders=("order_id", "size"),
        cm=("contribution_margin", "sum"),
        cm_per_order=("contribution_margin", "mean"),
        net_gmv=("net_gmv", "sum"),
    )
    left, right = st.columns(2)
    with left:
        fig = px.bar(city, x="city", y="cm_per_order", color="day_night", barmode="group", color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]}, title="Contribution margin per delivered order")
        money_axis(fig)
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(city, x="city", y="net_gmv", color="day_night", barmode="group", color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]}, title="Net GMV by city and daypart")
        money_axis(fig)
        st.plotly_chart(fig, width="stretch")
    st.dataframe(city.rename(columns={"city": "City", "day_night": "Daypart", "orders": "Orders", "cm": "Contribution margin (₹)", "cm_per_order": "CM / order (₹)", "net_gmv": "Net GMV (₹)"}).round(2), width="stretch", hide_index=True)
    hourly = orders.groupby(["hour", "city"], as_index=False).agg(
        orders=("order_id", "size"), cm_per_order=("contribution_margin", "mean")
    )
    fig = px.line(
        hourly, x="hour", y="cm_per_order", color="city", markers=True,
        hover_data={"orders": ":,", "cm_per_order": ":.2f"},
        title="Contribution margin per order by hour and city",
    )
    fig.update_xaxes(dtick=1, title="Local hour (IST)")
    fig.update_yaxes(title="Contribution margin per delivered order (₹)", tickprefix="₹")
    st.plotly_chart(fig, width="stretch")


def show_customers(orders):
    st.subheader("Customer behaviour")
    if orders.empty:
        show_empty()
        return
    activity = orders.groupby("customer_id").agg(
        total_orders=("order_id", "size"),
        night_orders=("is_night", "sum"),
        day_orders=("is_night", lambda s: (~s).sum()),
    )
    active_night = activity.loc[activity["night_orders"].gt(0)]
    left, right = st.columns(2)
    with left:
        freq = activity["total_orders"].value_counts().sort_index().rename_axis("Orders per customer").reset_index(name="Customers")
        fig = px.bar(freq.loc[freq["Orders per customer"].le(15)], x="Orders per customer", y="Customers", title="Order frequency per active customer")
        st.plotly_chart(fig, width="stretch")
    with right:
        behavior = pd.DataFrame({"Night customers": ["Night orders", "Day orders"], "Mean orders": [active_night["night_orders"].mean(), active_night["day_orders"].mean()]})
        fig = px.bar(behavior, x="Night customers", y="Mean orders", title="Night customers' ordering behaviour")
        st.plotly_chart(fig, width="stretch")
    repeat = active_night["night_orders"].ge(2).mean() * 100 if len(active_night) else 0
    st.caption(f"Night repeat rate in the selected scope: {repeat:.2f}% across {len(active_night):,} night customers. Day orders are measured within the same filtered date/hour/group scope.")


def show_experiment(orders, model, cities, selected_group):
    st.subheader("Experiment results")
    if orders.empty:
        show_empty("No delivered orders match these filters. Assigned users remain in the group denominators.")
    assignments = model["assignments"].merge(model["customers"][["customer_id", "city"]], on="customer_id", validate="one_to_one")
    if cities:
        assignments = assignments.loc[assignments["city"].isin(cities)]
    if selected_group != "All groups":
        assignments = assignments.loc[assignments["experiment_group"].eq(selected_group)]
    order_scope = orders.loc[orders["created_at_ist"].ge(LAUNCH)]
    user_orders = order_scope.groupby("customer_id").agg(
        order_count=("order_id", "size"),
        night_orders=("is_night", "sum"),
        gmv_per_user=("gmv", "sum"),
        cm_per_user=("contribution_margin", "sum"),
    )
    users = assignments.merge(user_orders, left_on="customer_id", right_index=True, how="left")
    for column in ["order_count", "night_orders", "gmv_per_user", "cm_per_user"]:
        users[column] = users[column].fillna(0.0)
    summary = users.groupby("experiment_group", as_index=False).agg(
        assigned_users=("customer_id", "nunique"),
        night_orders_per_user=("night_orders", "mean"),
        orders_per_user=("order_count", "mean"),
        gmv_per_user=("gmv_per_user", "mean"),
        cm_per_user=("cm_per_user", "mean"),
        total_orders=("order_count", "sum"),
        total_gmv=("gmv_per_user", "sum"),
    )
    summary["aov"] = summary["total_gmv"].div(summary["total_orders"].where(summary["total_orders"].gt(0)))
    left, right = st.columns(2)
    with left:
        fig = px.bar(summary, x="experiment_group", y="night_orders_per_user", color="experiment_group", title="Night orders per assigned user", text_auto=".3f")
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(summary, x="experiment_group", y="cm_per_user", color="experiment_group", title="Contribution margin per assigned user", text_auto=".2f")
        money_axis(fig)
        st.plotly_chart(fig, width="stretch")
    st.dataframe(summary.rename(columns={"experiment_group": "Group", "assigned_users": "Assigned users", "night_orders_per_user": "Night orders / user", "orders_per_user": "Orders / user", "gmv_per_user": "GMV / user (₹)", "aov": "AOV / order (₹)", "cm_per_user": "CM / user (₹)"})[["Group", "Assigned users", "Night orders / user", "Orders / user", "GMV / user (₹)", "AOV / order (₹)", "CM / user (₹)"]].round(3), width="stretch", hide_index=True)
    st.markdown("#### Full-population experiment inference")
    metrics = model["experiment"].metrics.set_index("metric")
    inference_specs = [
        ("night_conversion", "Night conversion", "percent"),
        ("night_orders", "Night orders / assigned user", "count"),
        ("all_orders", "All orders / assigned user", "count"),
        ("mean_order_value_when_active", "AOV / active user", "money"),
        ("contribution_margin", "Contribution margin / assigned user", "money"),
        ("night_contribution_margin", "Night CM / assigned user", "money"),
    ]
    inference_rows = []
    for metric_name, label, value_type in inference_specs:
        row = metrics.loc[metric_name]
        scale = 100 if value_type == "percent" else 1
        def fmt(value):
            value *= scale
            return f"₹{value:,.2f}" if value_type == "money" else (f"{value:.2f}%" if value_type == "percent" else f"{value:.4f}")
        if value_type == "percent":
            difference = f"{row['difference'] * 100:.2f} pp"
            interval = f"{row['difference_ci_low'] * 100:.2f} to {row['difference_ci_high'] * 100:.2f} pp"
        else:
            difference = fmt(row["difference"])
            interval = f"{fmt(row['difference_ci_low'])} to {fmt(row['difference_ci_high'])}"
        p_adjusted = row["p_value_holm_secondary"]
        inference_rows.append({
            "Outcome": label,
            "Control": fmt(row["control_mean"]),
            "Free delivery": fmt(row["free_mean"]),
            "Difference (free − control)": difference,
            "95% CI for difference": interval,
            "Relative lift": f"{row['relative_lift_pct']:.2f}%" if pd.notna(row["relative_lift_pct"]) else "—",
            "p-value": "<0.001" if row["p_value"] < 0.001 else f"{row['p_value']:.3f}",
            "Holm p": "—" if pd.isna(p_adjusted) else ("<0.001" if p_adjusted < 0.001 else f"{p_adjusted:.3f}"),
        })
    st.dataframe(pd.DataFrame(inference_rows), width="stretch", hide_index=True)
    st.caption("Randomized full-population, user-level intention-to-treat estimates; zero-order assigned users are included. This inference remains full-population while the descriptive charts above respond to dashboard filters. Secondary p-values use Holm adjustment; the primary night-order outcome is unadjusted.")
    trend = order_scope.groupby(["week_start", "experiment_group"], as_index=False).agg(night_orders=("is_night", "sum"), orders=("order_id", "size"))
    denominators = assignments.groupby("experiment_group")["customer_id"].nunique()
    trend["night_orders_per_user"] = trend.apply(lambda row: row["night_orders"] / denominators[row["experiment_group"]], axis=1)
    fig = px.line(trend, x="week_start", y="night_orders_per_user", color="experiment_group", markers=True, title="Night demand trend per assigned user")
    st.plotly_chart(fig, width="stretch")
    if selected_group != "All groups":
        st.info("The experiment-group filter selects one arm. Choose All groups to compare treatment with control.")
    st.caption("Randomization and pre-period balance checks are in reports/experiment_analysis.md.")


def show_operations(orders, model, cities, date_range, weeks):
    st.subheader("Operational intelligence")
    if orders.empty:
        show_empty()
        return
    demand = orders.groupby("hour", as_index=False).agg(orders=("order_id", "size"), rider_cost=("rider_cost", "mean"), avg_delay=("delivered_minutes", lambda s: (s - orders.loc[s.index, "promised_minutes"]).mean()))
    fig = go.Figure()
    fig.add_trace(go.Bar(x=demand["hour"], y=demand["orders"], name="Orders", marker_color=COLORS["night"]))
    fig.add_trace(go.Scatter(x=demand["hour"], y=demand["rider_cost"], name="Rider cost / order (₹)", yaxis="y2", line={"color": COLORS["amber"], "width": 3}))
    fig.update_layout(title="Hourly demand and rider cost", xaxis_title="Local hour (IST)", yaxis={"title": "Orders"}, yaxis2={"title": "Rider cost (₹)", "overlaying": "y", "side": "right"})
    st.plotly_chart(fig, width="stretch")
    left, right = st.columns(2)
    with left:
        delay = orders.assign(delay=orders["delivered_minutes"] - orders["promised_minutes"]).groupby("hour", as_index=False).agg(mean_delay=("delay", "mean"), late_share=("delay", lambda x: x.gt(0).mean() * 100))
        fig = px.line(delay, x="hour", y="mean_delay", markers=True, title="Average delivery delay by local hour")
        fig.update_yaxes(title="Minutes (negative is early)")
        st.plotly_chart(fig, width="stretch")
    with right:
        cost = orders.groupby("day_night", as_index=False).agg(rider_cost=("rider_cost", "mean"), packaging_cost=("packaging_cost", "mean"), store_cost=("store_cost", "mean"))
        long = cost.melt(id_vars="day_night", var_name="Cost type", value_name="INR / order")
        fig = px.bar(long, x="day_night", y="INR / order", color="Cost type", barmode="group", title="Average cost per delivered order")
        money_axis(fig)
        st.plotly_chart(fig, width="stretch")
    store_nights = model["store_nights"].copy()
    if cities:
        store_nights = store_nights.loc[store_nights["city"].isin(cities)]
    if date_range and len(date_range) == 2:
        store_nights = store_nights.loc[store_nights["order_date"].between(date_range[0], date_range[1])]
    if weeks:
        nights_date = pd.to_datetime(store_nights["order_date"])
        store_nights["week_start"] = (nights_date.dt.normalize() - pd.to_timedelta(nights_date.dt.weekday, unit="D")).dt.date
        store_nights = store_nights.loc[store_nights["week_start"].isin(weeks)]
    store_cost_cols = st.columns(3)
    with store_cost_cols[0]:
        st.metric("Night store-nights", f"{len(store_nights):,}")
    with store_cost_cols[1]:
        st.metric("Zero-order store-nights", f"{int(store_nights['is_zero_order_night'].sum()):,}")
    with store_cost_cols[2]:
        st.metric("Night store fixed cost", currency(store_nights["fixed_cost_inr"].sum()))
    st.caption("Store-night totals follow City, Date, and Week filters. Fixed store costs are operation-level costs, so Hour, Day/Night, and Experiment Group filters do not split them.")
    by_city = store_nights.groupby("city", as_index=False).agg(store_nights=("store_id", "size"), zero_order_nights=("is_zero_order_night", "sum"), fixed_cost=("fixed_cost_inr", "sum"))
    st.dataframe(by_city.rename(columns={"city": "City", "store_nights": "Store-nights", "zero_order_nights": "Zero-order store-nights", "fixed_cost": "Fixed cost (₹)"}), width="stretch", hide_index=True)


def show_data_quality(model):
    st.subheader("Data quality")
    quality = model["quality"]
    cols = st.columns(4)
    items = [
        ("Raw rows", quality["raw_rows"]),
        ("Clean delivered", quality["cleaned_delivered_rows"]),
        ("Duplicate rows removed", quality["duplicate_order_rows_removed"]),
        ("UTC timestamps converted", quality["utc_timestamp_rows"]),
        ("Raw test rows", quality["raw_test_rows_flagged"]),
        ("Unknown city rows", quality["unknown_city_rows"]),
        ("Invalid required rows", quality["invalid_required_rows"]),
        ("Unmatched refunds", quality["unmatched_refund_rows"]),
    ]
    for index, (label, value) in enumerate(items):
        with cols[index % 4]:
            st.metric(label, f"{value:,}")
    st.markdown("City aliases were mapped to four canonical cities. `legacy_pos` UTC values were converted to IST; `app` timestamps were localized as IST. Refund rows were retained and linked by the `-R` suffix.")
    st.caption("Full issue-by-issue row reconciliation: reports/data_quality_report.md")


def show_forecast(model, cities, date_range, weeks, hour_band, day_night, experiment_group):
    st.subheader("Four-week night demand forecast")
    if weeks:
        st.info("Clear the optional Week starts filter to forecast from a continuous date window.")
        return
    if hour_band != "All hours" or day_night == "Day":
        st.info("The forecast target is the full 00:00–03:59 IST window. Select All hours and All dayparts to view it.")
        return
    end = date_range[1] if date_range and len(date_range) == 2 else model["store_nights"]["order_date"].max()
    try:
        forecast = forecast_night_demand(
            model["orders"],
            start_date=date_range[0] if date_range and len(date_range) == 2 else None,
            end_date=end,
            observed_night_end=model["store_nights"]["order_date"].max(),
            cities=cities,
            experiment_group=experiment_group,
        )
    except ValueError as exc:
        st.warning(str(exc))
        return
    total = forecast.weekly[["predicted_night_orders", "lower_95_approx", "upper_95_approx"]].sum()
    kpis = st.columns(3)
    kpis[0].metric("Four-week night orders", f"{total['predicted_night_orders']:,.0f}")
    kpis[1].metric("Rolling backtest MAE", f"{forecast.backtest['selected_mae']:.1f} / day")
    kpis[2].metric("Backtest WAPE", f"{forecast.backtest['selected_wape_pct']:.2f}%")
    history = model["orders"].loc[
        model["orders"]["is_night"]
        & model["orders"]["created_at_ist"].ge(LAUNCH)
        & model["orders"]["order_date"].between(pd.Timestamp(forecast.backtest["training_start"]).date(), pd.Timestamp(forecast.backtest["training_end"]).date())
    ]
    if cities:
        history = history.loc[history["city"].isin(cities)]
    if experiment_group != "All groups":
        history = history.loc[history["experiment_group"].eq(experiment_group)]
    actual = history.groupby("order_date", as_index=False).agg(actual_orders=("order_id", "size"))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=actual["order_date"], y=actual["actual_orders"], mode="lines", name="Observed", line={"color": COLORS["ink"], "width": 2}))
    fig.add_trace(go.Scatter(x=forecast.daily["forecast_date"], y=forecast.daily["upper_95_approx"], mode="lines", line={"width": 0}, showlegend=False, name="Upper range"))
    fig.add_trace(go.Scatter(x=forecast.daily["forecast_date"], y=forecast.daily["lower_95_approx"], mode="lines", line={"width": 0}, fill="tonexty", fillcolor="rgba(99,91,255,.16)", name="Approx. 95% range"))
    fig.add_trace(go.Scatter(x=forecast.daily["forecast_date"], y=forecast.daily["predicted_night_orders"], mode="lines", name="Forecast", line={"color": COLORS["night"], "width": 3}))
    fig.update_layout(title=f"Observed and forecast night orders · {forecast.backtest['method']}", xaxis_title="Date", yaxis_title="Delivered night orders")
    st.plotly_chart(fig, width="stretch")
    weekly = forecast.weekly.rename(columns={"forecast_week": "Week", "forecast_start": "Start", "forecast_end": "End", "predicted_night_orders": "Forecast orders", "lower_95_approx": "Approx. low", "upper_95_approx": "Approx. high"}).round(0)
    st.dataframe(weekly, width="stretch", hide_index=True)
    st.caption("The forecast responds to City, Date, and Experiment Group. It always models the complete night window; clear Week and Hour filters. Day/Night may be All or Night.")
    st.caption(f"Backtest: {forecast.backtest['backtest_days']} rolling-origin days. The selected method was {forecast.backtest['method']} (MAE {forecast.backtest['selected_mae']:.1f}, WAPE {forecast.backtest['selected_wape_pct']:.2f}%). Ranges are approximate and not guarantees.")


def show_ask_data(orders, model):
    st.subheader("Ask the Data")
    st.caption("Ask a natural-language question about verified Zippto metrics. Answers show their calculation and use the current dashboard filters where applicable.")
    with st.expander("Example questions"):
        for question in SUGGESTED_QUESTIONS:
            st.markdown(f"- {question}")
    if "ask_data_messages" not in st.session_state:
        st.session_state.ask_data_messages = []
    for message in st.session_state.ask_data_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("calculation"):
                st.caption(f"Calculation: {message['calculation']}")
            if message.get("scope"):
                st.caption(message["scope"])
            if message.get("table") is not None:
                st.dataframe(message["table"], width="stretch", hide_index=True)
    prompt = st.chat_input("Ask about profitability, customers, the experiment, or forecast…")
    if prompt:
        answer = answer_question(prompt, orders, model)
        st.session_state.ask_data_messages.append({"role": "user", "content": prompt})
        st.session_state.ask_data_messages.append({"role": "assistant", **answer})
        st.rerun()


st.markdown("""
<style>
.stApp { background: #F5F7FB; color: #17233C; }
.block-container { max-width: 1440px; padding-top: 1.4rem; }
div[data-testid="stMetric"] { background: white; border: 1px solid #E5EAF2; border-radius: 14px; padding: 14px 16px; box-shadow: 0 3px 14px rgba(25, 42, 70, .04); }
div[data-testid="stMetricLabel"], div[data-testid="stMetricLabel"] * { color: #64748B !important; font-weight: 600; opacity: 1 !important; }
div[data-testid="stMetricValue"], div[data-testid="stMetricValue"] * { color: #17233C !important; font-weight: 700; }
section[data-testid="stSidebar"] { background: #FFFFFF; border-right: 1px solid #E5EAF2; }
button[data-baseweb="tab"] p { color: #64748B !important; }
button[data-baseweb="tab"][aria-selected="true"] p { color: #635BFF !important; }
header[data-testid="stHeader"] { background: transparent; }
.stAppDeployButton, [data-testid="stToolbar"] { display: none !important; }
h1, h2, h3 { letter-spacing: -.025em; }
</style>
""", unsafe_allow_html=True)

st.markdown("# 🦉 ZIPPTO OWL")
st.markdown("### Night Delivery Intelligence · India")
st.caption("Profitability, customer behaviour, and experiment evidence for Zippto's late-night delivery strategy.")

uploaded = st.sidebar.file_uploader("Dataset ZIP", type=["zip"], help="On Streamlit Cloud, upload the supplied Zippto v1.1 dataset ZIP. It is never added to the repository.")
if uploaded is not None:
    archive_bytes = uploaded.getvalue()
elif DEFAULT_ARCHIVE.is_file():
    archive_bytes = DEFAULT_ARCHIVE.read_bytes()
else:
    try:
        with st.spinner("Loading the supplied challenge dataset…"):
            archive_bytes = cached_public_dataset()
    except (requests.RequestException, TimeoutError, ValueError) as exc:
        st.warning("The challenge dataset could not be downloaded automatically.")
        st.info("Upload `zippto_night_owl_v1.1.zip` using the Dataset ZIP box in the sidebar.")
        st.caption(str(exc))
        st.stop()

with st.spinner("Preparing the cleaned analytical tables…"):
    model = cached_dashboard_data(archive_bytes)
orders_all = model["orders"]

st.sidebar.markdown("## Filters")
cities_available = sorted(orders_all["city"].dropna().unique())
selected_cities = st.sidebar.multiselect("City", cities_available, default=cities_available)
min_date = orders_all["order_date"].min()
max_date = max(orders_all["order_date"].max(), model["store_nights"]["order_date"].max())
date_range = st.sidebar.date_input("Date range", value=(min_date, max_date), min_value=min_date, max_value=max_date)
week_options = sorted(orders_all["week_start"].dropna().unique())
selected_weeks = st.sidebar.multiselect("Week starts (optional)", week_options, format_func=lambda date: date.strftime("%d %b %Y"))
hour_options = ["All hours"] + sorted(orders_all["hour_band"].unique())
selected_hour = st.sidebar.selectbox("Hour band", hour_options)
selected_daypart = st.sidebar.selectbox("Day / night", ["All dayparts", "Night", "Day"])
selected_group = st.sidebar.selectbox("Experiment group", ["All groups", "free_delivery", "control"])

filtered = apply_filters(orders_all, selected_cities, date_range, selected_weeks, selected_hour, selected_daypart, selected_group)
st.sidebar.caption(f"{len(filtered):,} delivered orders in current scope")

tabs = st.tabs(["Executive overview", "Night vs day", "City profitability", "Customer behaviour", "Experiment", "Forecast", "Ask the Data", "Operations", "Data quality"])
with tabs[0]:
    show_overview(filtered)
with tabs[1]:
    show_day_night(filtered)
with tabs[2]:
    show_city(filtered)
with tabs[3]:
    show_customers(filtered)
with tabs[4]:
    show_experiment(filtered, model, selected_cities, selected_group)
with tabs[5]:
    show_forecast(model, selected_cities, date_range, selected_weeks, selected_hour, selected_daypart, selected_group)
with tabs[6]:
    show_ask_data(filtered, model)
with tabs[7]:
    show_operations(filtered, model, selected_cities, date_range, selected_weeks)
with tabs[8]:
    show_data_quality(model)
