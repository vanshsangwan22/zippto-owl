import pandas as pd

from src.unit_economics import calculate_unit_economics


def _event(order_id, status, time, gmv, discount=0.0, delivery_fee=15.0, refund_of=None):
    return {
        "order_id": order_id,
        "customer_id": "C1",
        "store_id": "S1",
        "rider_id": "R1",
        "city": "Mumbai",
        "created_at_ist": pd.Timestamp(time, tz="Asia/Kolkata"),
        "status": status,
        "gmv": gmv,
        "discount": discount,
        "delivery_fee": delivery_fee,
        "refund_of_order_id": refund_of,
    }


def test_unit_economics_reconciles_refunds_and_zero_order_store_night_cost():
    orders = pd.DataFrame([
        _event("N1", "DELIVERED", "2026-09-28 01:00:00", 100.0),
        _event("N1-R", "REFUNDED", "2026-09-28 01:00:00", -50.0, delivery_fee=0.0, refund_of="N1"),
        _event("D1", "DELIVERED", "2026-09-29 12:00:00", 100.0, discount=10.0),
    ])
    stores = pd.DataFrame([{"store_id": "S1", "city": "Mumbai", "night_enabled": True}])
    rider_costs = pd.DataFrame([{"hour": hour, "rider_cost_per_order": 58.0 if hour < 4 else 34.0} for hour in range(24)])
    cost_sheet = {
        "gross_margin_on_goods": 0.22,
        "packaging_cost_per_order": 7.0,
        "night_store_cost_per_store_per_night_inr": 2300.0,
    }

    result = calculate_unit_economics(orders, stores, rider_costs, cost_sheet)
    night = result.day_night.set_index("day_night").loc["Night"]
    day = result.day_night.set_index("day_night").loc["Day"]
    assert night["net_revenue_inr"] == 26.0
    assert night["active_store_cost_inr"] == 2300.0
    assert night["allocated_stranded_store_cost_inr"] == 2300.0
    assert night["contribution_margin_inr"] == -4639.0
    assert day["net_revenue_inr"] == 34.8
    assert round(day["contribution_margin_inr"], 2) == -6.20
    assert result.costs["store_night_count"] == 2
    assert result.costs["zero_order_store_night_count"] == 1
    assert result.costs["night_store_cost_total_inr"] == 4600.0
    assert result.costs["unallocated_zero_order_store_cost_inr"] == 0.0
