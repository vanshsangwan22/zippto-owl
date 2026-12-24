"""Auditable GMV, revenue, cost, and contribution-margin calculations."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

IST = "Asia/Kolkata"
LAUNCH = pd.Timestamp("2026-09-28 00:00:00", tz=IST)


@dataclass
class UnitEconomicsResult:
    orders: pd.DataFrame
    store_nights: pd.DataFrame
    day_night: pd.DataFrame
    city_day_night: pd.DataFrame
    hour_band: pd.DataFrame
    costs: dict


def _summarize(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    grouped = frame.groupby(keys, dropna=False, observed=True)
    result = grouped.agg(
        delivered_orders=("order_id", "size"),
        gross_gmv_inr=("gmv", "sum"),
        refund_gmv_inr=("refund_gmv", "sum"),
        net_gmv_inr=("net_gmv", "sum"),
        discounts_inr=("discount", "sum"),
        delivery_fees_inr=("delivery_fee", "sum"),
        net_revenue_inr=("net_revenue", "sum"),
        rider_cost_inr=("rider_cost", "sum"),
        packaging_cost_inr=("packaging_cost", "sum"),
        active_store_cost_inr=("active_store_cost", "sum"),
        allocated_stranded_store_cost_inr=("stranded_store_cost", "sum"),
    ).reset_index()
    result["contribution_margin_inr"] = (
        result["net_revenue_inr"] - result["rider_cost_inr"] - result["packaging_cost_inr"]
        - result["active_store_cost_inr"] - result["allocated_stranded_store_cost_inr"]
    )
    result["contribution_margin_per_order_inr"] = result["contribution_margin_inr"] / result["delivered_orders"]
    result["aov_gmv_inr"] = result["gross_gmv_inr"] / result["delivered_orders"]
    return result


def calculate_unit_economics(
    cleaned_orders: pd.DataFrame,
    stores: pd.DataFrame,
    cost_rider_by_hour: pd.DataFrame,
    cost_sheet: dict,
) -> UnitEconomicsResult:
    """Calculate post-launch delivered-order economics and full store-night costs.

    Active store-night fixed costs are divided over the delivered orders at that
    store on that night. Costs for zero-order nights are retained as stranded
    fixed cost and allocated across that store's post-launch night orders by
    their order shares for city/hour/per-order reporting. A store with no night
    orders leaves its cost visible in ``costs`` as unallocated stranded cost.
    """
    data = cleaned_orders.copy()
    data["created_at_ist"] = pd.to_datetime(data["created_at_ist"], utc=True).dt.tz_convert(IST)
    data["order_date"] = data["created_at_ist"].dt.date
    data["hour"] = data["created_at_ist"].dt.hour
    data["is_night"] = data["hour"].lt(4)

    delivered = data.loc[data["status"].eq("DELIVERED")].copy()
    refunds = data.loc[data["status"].eq("REFUNDED"), ["refund_of_order_id", "gmv"]].copy()
    refunds = refunds.groupby("refund_of_order_id", as_index=False).agg(refund_gmv=("gmv", "sum"))
    delivered = delivered.drop(columns="refund_of_order_id", errors="ignore")
    delivered = delivered.merge(
        refunds, left_on="order_id", right_on="refund_of_order_id", how="left", validate="one_to_one"
    ).drop(columns="refund_of_order_id")
    delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)

    delivered["since_launch"] = delivered["created_at_ist"].ge(LAUNCH)
    delivered = delivered.loc[delivered["since_launch"]].copy()
    delivered["net_gmv"] = delivered["gmv"] + delivered["refund_gmv"]
    margin = float(cost_sheet["gross_margin_on_goods"])
    delivered["net_revenue"] = margin * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"] + margin * delivered["refund_gmv"]
    delivered["rider_cost"] = delivered["hour"].map(cost_rider_by_hour.set_index("hour")["rider_cost_per_order"])
    if delivered["rider_cost"].isna().any():
        raise ValueError("A delivered order hour is missing a rider-cost lookup")
    delivered["packaging_cost"] = float(cost_sheet["packaging_cost_per_order"])
    delivered["active_store_cost"] = 0.0
    delivered["stranded_store_cost"] = 0.0

    night_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    last_observed = data["created_at_ist"].max()
    # Count a date's fixed cost only if its complete 00:00–04:00 window was observed.
    last_night_date = last_observed.date() if last_observed.hour >= 4 else (last_observed - pd.Timedelta(days=1)).date()
    night_dates = pd.date_range(LAUNCH.normalize(), pd.Timestamp(last_night_date, tz=IST), freq="D").date
    enabled_stores = stores.loc[stores["night_enabled"].astype(bool), ["store_id", "city"]]
    store_nights = pd.MultiIndex.from_product(
        [enabled_stores["store_id"], night_dates], names=["store_id", "order_date"]
    ).to_frame(index=False).merge(enabled_stores, on="store_id", how="left", validate="many_to_one")
    night_orders = delivered.loc[delivered["is_night"], ["order_id", "store_id", "order_date", "hour"]]
    if not set(night_orders["store_id"]).issubset(set(enabled_stores["store_id"])):
        raise ValueError("Night orders exist for stores not marked night_enabled")
    counts = night_orders.groupby(["store_id", "order_date"], as_index=False).agg(night_order_count=("order_id", "size"))
    store_nights = store_nights.merge(counts, on=["store_id", "order_date"], how="left", validate="one_to_one")
    store_nights["night_order_count"] = store_nights["night_order_count"].fillna(0).astype(int)
    store_nights["fixed_cost_inr"] = night_cost
    store_nights["active_cost_per_order_inr"] = store_nights["fixed_cost_inr"].div(
        store_nights["night_order_count"].where(store_nights["night_order_count"].gt(0))
    ).fillna(0.0)
    store_nights["is_zero_order_night"] = store_nights["night_order_count"].eq(0)

    active_alloc = store_nights.loc[~store_nights["is_zero_order_night"], ["store_id", "order_date", "active_cost_per_order_inr"]]
    delivered = delivered.merge(active_alloc, on=["store_id", "order_date"], how="left", validate="many_to_one")
    delivered["active_store_cost"] = delivered["active_cost_per_order_inr"].fillna(0.0).where(delivered["is_night"], 0.0)
    delivered = delivered.drop(columns="active_cost_per_order_inr")

    zero_cost_by_store = store_nights.loc[store_nights["is_zero_order_night"]].groupby("store_id")["fixed_cost_inr"].sum()
    store_total_orders = night_orders.groupby("store_id").size()
    store_stranded_per_order = zero_cost_by_store.div(store_total_orders).fillna(0.0)
    delivered["stranded_store_cost"] = delivered["store_id"].map(store_stranded_per_order).fillna(0.0).where(delivered["is_night"], 0.0)

    # Aggregate accounting check: all store-night costs are represented once.
    total_store_cost = float(store_nights["fixed_cost_inr"].sum())
    represented_store_cost = float(delivered["active_store_cost"].sum() + delivered["stranded_store_cost"].sum())
    unallocated_zero_order_cost = float(zero_cost_by_store.loc[~zero_cost_by_store.index.isin(store_total_orders.index)].sum())
    if abs((represented_store_cost + unallocated_zero_order_cost) - total_store_cost) > 0.01:
        raise AssertionError("Store-night fixed cost allocation does not reconcile")

    delivered["contribution_margin"] = (
        delivered["net_revenue"] - delivered["rider_cost"] - delivered["packaging_cost"]
        - delivered["active_store_cost"] - delivered["stranded_store_cost"]
    )
    delivered["day_night"] = delivered["is_night"].map({True: "Night", False: "Day"})
    delivered["hour_band"] = delivered["hour"].map(lambda hour: f"{hour:02d}:00–{hour + 1:02d}:00")

    day_night = _summarize(delivered, ["day_night"])
    city_day_night = _summarize(delivered, ["city", "day_night"])
    hour_band = _summarize(delivered, ["hour", "hour_band", "day_night"])
    zero_order_nights = int(store_nights["is_zero_order_night"].sum())
    costs = {
        "store_night_count": int(len(store_nights)),
        "zero_order_store_night_count": zero_order_nights,
        "night_store_cost_total_inr": total_store_cost,
        "night_store_cost_on_active_nights_inr": float(store_nights.loc[~store_nights["is_zero_order_night"], "fixed_cost_inr"].sum()),
        "zero_order_store_night_cost_inr": float(store_nights.loc[store_nights["is_zero_order_night"], "fixed_cost_inr"].sum()),
        "unallocated_zero_order_store_cost_inr": unallocated_zero_order_cost,
        "last_observed_timestamp_ist": str(last_observed),
        "last_complete_night_date_ist": str(last_night_date),
        "gross_margin_on_goods": margin,
        "packaging_cost_per_order_inr": float(cost_sheet["packaging_cost_per_order"]),
    }
    return UnitEconomicsResult(delivered, store_nights, day_night, city_day_night, hour_band, costs)
