"""Prepare the filtered order and customer tables used by the Streamlit dashboard."""

from __future__ import annotations

import pandas as pd

from src.data_cleaning import clean_dataset
from src.data_loader import load_dataset
from src.experiment import analyze_experiment
from src.forecasting import forecast_night_demand
from src.unit_economics import LAUNCH, calculate_unit_economics


def build_dashboard_data(archive: str | bytes) -> dict:
    source = load_dataset(archive)
    cleaned = clean_dataset(source)
    unit = calculate_unit_economics(cleaned.orders, cleaned.stores, cleaned.cost_rider_by_hour, source["cost_sheet"])
    experiment = analyze_experiment(cleaned, unit)
    forecast = forecast_night_demand(unit.orders, observed_night_end=unit.store_nights["order_date"].max())

    delivered = cleaned.orders.loc[cleaned.orders["status"].eq("DELIVERED")].copy()
    refunds = cleaned.orders.loc[cleaned.orders["status"].eq("REFUNDED")].groupby(
        "refund_of_order_id", as_index=False
    ).agg(refund_gmv=("gmv", "sum"))
    delivered = delivered.drop(columns="refund_of_order_id", errors="ignore").merge(
        refunds, left_on="order_id", right_on="refund_of_order_id", how="left", validate="one_to_one"
    ).drop(columns="refund_of_order_id")
    delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)
    delivered["net_gmv"] = delivered["gmv"] + delivered["refund_gmv"]
    delivered["hour"] = delivered["created_at_ist"].dt.hour
    delivered["is_night"] = delivered["hour"].lt(4)
    delivered["day_night"] = delivered["is_night"].map({True: "Night", False: "Day"})
    delivered["hour_band"] = delivered["hour"].map(lambda h: f"{h:02d}:00–{h + 1:02d}:00")
    delivered["order_date"] = delivered["created_at_ist"].dt.date
    local_days = delivered["created_at_ist"].dt.tz_localize(None).dt.normalize()
    delivered["week_start"] = (local_days - pd.to_timedelta(local_days.dt.weekday, unit="D")).dt.date
    delivered["rider_cost"] = delivered["hour"].map(cleaned.cost_rider_by_hour.set_index("hour")["rider_cost_per_order"])
    delivered["packaging_cost"] = float(source["cost_sheet"]["packaging_cost_per_order"])
    margin = float(source["cost_sheet"]["gross_margin_on_goods"])
    delivered["net_revenue"] = margin * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"] + margin * delivered["refund_gmv"]
    delivered["contribution_margin"] = delivered["net_revenue"] - delivered["rider_cost"] - delivered["packaging_cost"]
    delivered = delivered.drop(columns="refund_of_order_id", errors="ignore")

    post_launch_cm = unit.orders.set_index("order_id")["contribution_margin"]
    post_launch_mask = delivered["created_at_ist"].ge(LAUNCH)
    delivered.loc[post_launch_mask, "contribution_margin"] = delivered.loc[post_launch_mask, "order_id"].map(post_launch_cm)
    delivered["contribution_margin"] = delivered["contribution_margin"].fillna(0.0)
    delivered["store_cost"] = delivered["net_revenue"] - delivered["rider_cost"] - delivered["packaging_cost"] - delivered["contribution_margin"]

    groups = cleaned.assignments.set_index("customer_id")["experiment_group"]
    delivered["experiment_group"] = delivered["customer_id"].map(groups)
    customers = cleaned.customers.copy()
    customers["experiment_group"] = customers["customer_id"].map(groups)
    return {
        "orders": delivered,
        "customers": customers,
        "assignments": cleaned.assignments.copy(),
        "stores": cleaned.stores.copy(),
        "riders": cleaned.riders.copy(),
        "cost_rider_by_hour": cleaned.cost_rider_by_hour.copy(),
        "quality": cleaned.quality.copy(),
        "experiment": experiment,
        "forecast": forecast,
        "store_nights": unit.store_nights.copy(),
        "cost_sheet": source["cost_sheet"],
    }
