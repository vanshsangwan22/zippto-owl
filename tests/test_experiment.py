import numpy as np
import pandas as pd

from src.experiment import _compare, _newcombe_diff_ci, _user_metrics, _weekly_results


def test_binary_difference_interval_is_finite():
    low, high = _newcombe_diff_ci(60, 100, 50, 100)
    assert low < 0.10 < high
    assert np.isfinite(low) and np.isfinite(high)


def test_relative_lift_is_not_reported_from_negative_control_mean():
    users = pd.DataFrame({
        "experiment_group": ["free_delivery", "free_delivery", "control", "control"],
        "cm": [-1.0, -3.0, -2.0, -4.0],
    })
    result = _compare(users, "cm")
    assert result["difference"] == 1.0
    assert np.isnan(result["relative_lift_pct"])
    assert np.isfinite(result["difference_ci_low"])


def test_weekly_user_panel_keeps_zero_order_assignees():
    assignments = pd.DataFrame([
        {"customer_id": "F1", "experiment_group": "free_delivery"},
        {"customer_id": "F2", "experiment_group": "free_delivery"},
        {"customer_id": "C1", "experiment_group": "control"},
        {"customer_id": "C2", "experiment_group": "control"},
    ])
    delivered = pd.DataFrame([
        {"customer_id": "F1", "order_id": "O1", "created_at_ist": pd.Timestamp("2026-09-28 01:00", tz="Asia/Kolkata"), "hour": 1, "gmv": 100.0},
    ])
    weekly = _weekly_results(assignments, delivered, weeks=1)
    assert set(weekly.assigned_users) == {2}
    assert weekly.loc[weekly.experiment_group.eq("free_delivery"), "night_orders_per_user"].iloc[0] == 0.5

