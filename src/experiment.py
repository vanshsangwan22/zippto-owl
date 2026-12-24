"""User-level intention-to-treat analysis for the free-delivery experiment."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from src.unit_economics import IST, LAUNCH

GROUPS = ("free_delivery", "control")
FULL_WEEKS = 8


@dataclass
class ExperimentResult:
    users: pd.DataFrame
    metrics: pd.DataFrame
    city_balance: pd.DataFrame
    preperiod_balance: pd.DataFrame
    weekly: pd.DataFrame
    randomization: dict
    compliance: pd.DataFrame


def _newcombe_diff_ci(x1: int, n1: int, x0: int, n0: int, alpha: float = 0.05) -> tuple[float, float]:
    """Newcombe hybrid-score CI for the free-minus-control proportion difference."""
    p1, p0 = x1 / n1, x0 / n0
    lo1, hi1 = proportion_confint(x1, n1, alpha=alpha, method="wilson")
    lo0, hi0 = proportion_confint(x0, n0, alpha=alpha, method="wilson")
    difference = p1 - p0
    lower = difference - np.sqrt((p1 - lo1) ** 2 + (hi0 - p0) ** 2)
    upper = difference + np.sqrt((hi1 - p1) ** 2 + (p0 - lo0) ** 2)
    return float(lower), float(upper)


def _mean_diff_ci(free: np.ndarray, control: np.ndarray, alpha: float = 0.05) -> tuple[float, float, float]:
    """Welch difference of means, standard error, and large-sample t interval."""
    n1, n0 = len(free), len(control)
    v1, v0 = np.var(free, ddof=1), np.var(control, ddof=1)
    se2 = v1 / n1 + v0 / n0
    se = np.sqrt(se2)
    df = se2**2 / ((v1 / n1) ** 2 / (n1 - 1) + (v0 / n0) ** 2 / (n0 - 1))
    critical = stats.t.ppf(1 - alpha / 2, df)
    difference = float(np.mean(free) - np.mean(control))
    return difference - critical * se, difference + critical * se, float(se)


def _compare(users: pd.DataFrame, metric: str, binary: bool = False) -> dict:
    free = users.loc[users["experiment_group"].eq(GROUPS[0]), metric].dropna().astype(float).to_numpy()
    control = users.loc[users["experiment_group"].eq(GROUPS[1]), metric].dropna().astype(float).to_numpy()
    m1, m0 = float(np.mean(free)), float(np.mean(control))
    diff = m1 - m0
    if binary:
        x1, x0 = int(free.sum()), int(control.sum())
        ci_low, ci_high = _newcombe_diff_ci(x1, len(free), x0, len(control))
        _, p_value = proportions_ztest([x1, x0], [len(free), len(control)], alternative="two-sided")
    else:
        _, p_value = stats.ttest_ind(free, control, equal_var=False, nan_policy="omit")
        ci_low, ci_high, _ = _mean_diff_ci(free, control)
    # Relative lift is not meaningful when the control mean is zero or negative.
    lift = (m1 / m0 - 1) * 100 if m0 > 0 else np.nan
    if m0 > 0:
        var1, var0 = np.var(free, ddof=1), np.var(control, ddof=1)
        se_lift = 100 * np.sqrt(var1 / len(free) / m0**2 + m1**2 * var0 / len(control) / m0**4)
        lift_low, lift_high = lift - 1.96 * se_lift, lift + 1.96 * se_lift
    else:
        lift_low, lift_high = np.nan, np.nan
    return {
        "metric": metric,
        "free_mean": m1,
        "control_mean": m0,
        "difference": diff,
        "difference_ci_low": ci_low,
        "difference_ci_high": ci_high,
        "relative_lift_pct": lift,
        "lift_ci_low_pct_delta": lift_low,
        "lift_ci_high_pct_delta": lift_high,
        "p_value": float(p_value),
        "n_free": len(free),
        "n_control": len(control),
    }


def _user_metrics(assignments: pd.DataFrame, customers: pd.DataFrame, delivered: pd.DataFrame) -> pd.DataFrame:
    users = assignments[["customer_id", "experiment_group"]].merge(
        customers[["customer_id", "city"]], on="customer_id", how="left", validate="one_to_one"
    )
    delivered = delivered.copy()
    delivered["is_night"] = delivered["hour"].lt(4)
    delivered["is_day"] = ~delivered["is_night"]
    delivered["gmv_night"] = delivered["gmv"].where(delivered["is_night"], 0.0)
    delivered["gmv_day"] = delivered["gmv"].where(delivered["is_day"], 0.0)
    delivered["cm_night"] = delivered["contribution_margin"].where(delivered["is_night"], 0.0)
    delivered["cm_day"] = delivered["contribution_margin"].where(delivered["is_day"], 0.0)
    orders_by_user = delivered.groupby("customer_id").agg(
        all_orders=("order_id", "size"),
        night_orders=("is_night", "sum"),
        day_orders=("is_day", "sum"),
        total_gmv=("gmv", "sum"),
        night_gmv=("gmv_night", "sum"),
        day_gmv=("gmv_day", "sum"),
        contribution_margin=("contribution_margin", "sum"),
        night_contribution_margin=("cm_night", "sum"),
        day_contribution_margin=("cm_day", "sum"),
    )
    aov = delivered.groupby("customer_id")["gmv"].mean().rename("mean_order_value_when_active")
    users = users.join(orders_by_user, on="customer_id").join(aov, on="customer_id")
    numeric = [
        "all_orders", "night_orders", "day_orders", "total_gmv", "night_gmv", "day_gmv",
        "contribution_margin", "night_contribution_margin", "day_contribution_margin",
    ]
    users[numeric] = users[numeric].fillna(0.0)
    users["any_order_conversion"] = users["all_orders"].gt(0).astype(int)
    users["night_conversion"] = users["night_orders"].gt(0).astype(int)
    users["day_conversion"] = users["day_orders"].gt(0).astype(int)
    return users


def _weekly_results(assignments: pd.DataFrame, delivered: pd.DataFrame, weeks: int = FULL_WEEKS) -> pd.DataFrame:
    panel = assignments[["customer_id", "experiment_group"]].assign(_join=1).merge(
        pd.DataFrame({"experiment_week": range(1, weeks + 1), "_join": 1}), on="_join"
    ).drop(columns="_join")
    order_weeks = delivered.copy()
    elapsed_days = (order_weeks["created_at_ist"] - LAUNCH).dt.days
    order_weeks["experiment_week"] = elapsed_days.floordiv(7).add(1)
    order_weeks = order_weeks.loc[order_weeks["experiment_week"].between(1, weeks)].copy()
    counts = order_weeks.assign(is_night=order_weeks["hour"].lt(4)).groupby(
        ["customer_id", "experiment_week"], as_index=False
    ).agg(
        total_orders=("order_id", "size"),
        night_orders=("is_night", "sum"),
        gmv=("gmv", "sum"),
    )
    panel = panel.merge(counts, on=["customer_id", "experiment_week"], how="left", validate="one_to_one")
    panel[["total_orders", "night_orders", "gmv"]] = panel[["total_orders", "night_orders", "gmv"]].fillna(0.0)
    weekly = panel.groupby(["experiment_week", "experiment_group"], as_index=False).agg(
        assigned_users=("customer_id", "nunique"),
        night_orders_per_user=("night_orders", "mean"),
        night_conversion=("night_orders", lambda x: x.gt(0).mean()),
        all_orders_per_user=("total_orders", "mean"),
        gmv_per_user=("gmv", "mean"),
    )
    return weekly


def analyze_experiment(cleaned, unit_economics) -> ExperimentResult:
    """Validate assignment and estimate user-level intention-to-treat outcomes."""
    assignments = cleaned.assignments.copy()
    customers = cleaned.customers.copy()
    if assignments["customer_id"].duplicated().any():
        raise ValueError("Duplicate experiment assignments found")
    if set(assignments["experiment_group"]) != set(GROUPS):
        raise ValueError("Experiment groups do not match the two documented arms")
    assigned_at = pd.to_datetime(assignments["assigned_at"], errors="coerce")
    if assigned_at.isna().any() or not assigned_at.eq(LAUNCH.tz_localize(None)).all():
        raise ValueError("Experiment assignment dates are missing or inconsistent with launch")
    if set(assignments["customer_id"]) != set(customers["customer_id"]):
        raise ValueError("Experiment assignment population does not match customer dimension")

    pre = cleaned.orders.loc[
        cleaned.orders["status"].eq("DELIVERED") & cleaned.orders["created_at_ist"].lt(LAUNCH)
    ].groupby("customer_id").agg(
        pre_orders=("order_id", "size"),
        pre_gmv=("gmv", "sum"),
    )
    users = assignments[["customer_id", "experiment_group"]].join(pre, on="customer_id")
    users[["pre_orders", "pre_gmv"]] = users[["pre_orders", "pre_gmv"]].fillna(0.0)
    users = users.merge(customers[["customer_id", "city"]], on="customer_id", how="left", validate="one_to_one")

    group_counts = users["experiment_group"].value_counts().reindex(GROUPS)
    ratio_test = stats.chisquare(group_counts.to_numpy(), f_exp=np.repeat(group_counts.sum() / 2, 2))
    city_balance = pd.crosstab(users["city"], users["experiment_group"]).reindex(columns=GROUPS, fill_value=0)
    city_chi2 = stats.chi2_contingency(city_balance.to_numpy(), correction=False)
    city_balance = city_balance.reset_index()
    city_balance["free_share"] = city_balance[GROUPS[0]] / city_balance[GROUPS[0]].sum()
    city_balance["control_share"] = city_balance[GROUPS[1]] / city_balance[GROUPS[1]].sum()

    pre_rows = []
    for metric in ["pre_orders", "pre_gmv"]:
        sub = users[["experiment_group", metric]].rename(columns={metric: "value"})
        result = _compare(sub, "value")
        pooled_sd = np.sqrt((sub.loc[sub.experiment_group.eq(GROUPS[0]), "value"].var(ddof=1) + sub.loc[sub.experiment_group.eq(GROUPS[1]), "value"].var(ddof=1)) / 2)
        pre_rows.append({
            **result,
            "metric": metric,
            "standardized_mean_difference": result["difference"] / pooled_sd if pooled_sd else np.nan,
        })
    preperiod_balance = pd.DataFrame(pre_rows)

    delivered = unit_economics.orders.copy()
    user_outcomes = _user_metrics(assignments, customers, delivered)
    binary_metrics = {"night_conversion", "day_conversion", "any_order_conversion"}
    metrics = [
        "night_conversion", "night_orders", "all_orders", "day_conversion", "day_orders",
        "any_order_conversion", "total_gmv", "night_gmv", "day_gmv", "contribution_margin",
        "night_contribution_margin", "day_contribution_margin", "mean_order_value_when_active",
    ]
    rows = [_compare(user_outcomes, metric, binary=metric in binary_metrics) for metric in metrics]
    metrics_table = pd.DataFrame(rows)
    secondary = metrics_table["metric"].ne("night_orders")
    metrics_table["p_value_holm_secondary"] = np.nan
    metrics_table.loc[secondary, "p_value_holm_secondary"] = multipletests(
        metrics_table.loc[secondary, "p_value"], method="holm"
    )[1]
    metrics_table["primary_outcome"] = metrics_table["metric"].eq("night_orders")

    weekly = _weekly_results(assignments, delivered)
    weekly_free = weekly.loc[weekly["experiment_group"].eq(GROUPS[0]), ["experiment_week", "night_orders_per_user", "night_conversion"]].rename(
        columns={"night_orders_per_user": "free_night_orders_per_user", "night_conversion": "free_night_conversion"}
    )
    weekly_control = weekly.loc[weekly["experiment_group"].eq(GROUPS[1]), ["experiment_week", "night_orders_per_user", "night_conversion"]].rename(
        columns={"night_orders_per_user": "control_night_orders_per_user", "night_conversion": "control_night_conversion"}
    )
    weekly = weekly_free.merge(weekly_control, on="experiment_week", validate="one_to_one")
    weekly["night_orders_lift_pct"] = (weekly["free_night_orders_per_user"] / weekly["control_night_orders_per_user"] - 1) * 100
    weekly["night_conversion_diff_pp"] = (weekly["free_night_conversion"] - weekly["control_night_conversion"]) * 100

    order_groups = delivered.merge(assignments[["customer_id", "experiment_group"]], on="customer_id", validate="many_to_one")
    compliance = order_groups.loc[order_groups["is_night"]].groupby("experiment_group").agg(
        night_orders=("order_id", "size"),
        zero_delivery_fee_share=("delivery_fee", lambda x: x.eq(0).mean()),
        mean_delivery_fee_inr=("delivery_fee", "mean"),
    ).reset_index()

    randomization = {
        "assigned_users": int(len(assignments)),
        "free_delivery_users": int(group_counts[GROUPS[0]]),
        "control_users": int(group_counts[GROUPS[1]]),
        "sample_ratio_chi2": float(ratio_test.statistic),
        "sample_ratio_p_value": float(ratio_test.pvalue),
        "city_balance_chi2": float(city_chi2.statistic),
        "city_balance_p_value": float(city_chi2.pvalue),
        "assignment_missing_or_extra_users": 0,
        "duplicate_assignments": 0,
        "inconsistent_assignment_dates": 0,
        "experiment_weeks_in_novelty_table": FULL_WEEKS,
    }
    return ExperimentResult(user_outcomes, metrics_table, city_balance, preperiod_balance, weekly, randomization, compliance)
