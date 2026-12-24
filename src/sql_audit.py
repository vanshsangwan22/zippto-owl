"""Execute DuckDB SQL versions of the business answers and compare to Python."""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

from src.data_cleaning import clean_dataset
from src.data_loader import load_dataset
from src.unit_economics import calculate_unit_economics


def _named_queries(text: str) -> dict[str, str]:
    parts = re.split(r"(?m)^-- query:\s*([a-z0-9_]+)\s*$", text)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def _number(value) -> float:
    return float(value)


def run_sql_audit(archive_path: str | Path) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    source = load_dataset(archive_path)
    cleaned = clean_dataset(source)
    unit = calculate_unit_economics(cleaned.orders, cleaned.stores, cleaned.cost_rider_by_hour, source["cost_sheet"])

    conn = duckdb.connect(database=":memory:")
    conn.register("raw_orders", source["orders"])
    conn.register("clean_orders", cleaned.orders)
    conn.register("stores", cleaned.stores)
    conn.register("assignments", cleaned.assignments)
    conn.register("rider_costs", cleaned.cost_rider_by_hour)
    conn.register("cost_sheet", pd.DataFrame([source["cost_sheet"]]))
    conn.execute(Path("sql/unit_economics.sql").read_text(encoding="utf-8"))
    queries = _named_queries(Path("sql/business_questions.sql").read_text(encoding="utf-8"))
    results = {name: conn.execute(query).fetchdf() for name, query in queries.items()}

    night = unit.orders.loc[unit.orders["is_night"]]
    night_per_user = night.groupby("customer_id").size()
    refund_rates = {}
    for period, frame in unit.orders.groupby("day_night"):
        refund_rates[period] = abs(frame["refund_gmv"].sum()) / frame["gmv"].sum() * 100
    user_nights = cleaned.assignments[["customer_id", "experiment_group"]].copy()
    user_nights = user_nights.join(night.groupby("customer_id").size().rename("night_orders"), on="customer_id")
    user_nights["night_orders"] = user_nights["night_orders"].fillna(0)
    experiment_expected = user_nights.groupby("experiment_group").agg(
        assigned_users=("customer_id", "nunique"),
        total_night_orders=("night_orders", "sum"),
        night_orders_per_assigned_user=("night_orders", "mean"),
    )
    daypart_expected = unit.day_night.set_index("day_night")
    city_expected = unit.orders.groupby("city")["net_gmv"].sum()
    worst_city = unit.city_day_night.loc[unit.city_day_night["day_night"].eq("Night")].sort_values("contribution_margin_per_order_inr").iloc[0]

    checks: list[dict] = []

    def check(name: str, metric: str, python_value, sql_value, tolerance: float = 0.01) -> None:
        delta = abs(float(python_value) - float(sql_value))
        checks.append({"query": name, "metric": metric, "python_value": python_value, "duckdb_value": sql_value, "absolute_difference": delta, "passed": delta <= tolerance})

    q = results["q1_delivered_all_period"].iloc[0]
    check("Q1 delivered all period", "delivered_orders", int(cleaned.orders.status.eq("DELIVERED").sum()), int(q.delivered_orders), 0)
    q2 = results["q2_net_gmv_by_city"].set_index("city")["net_gmv_inr"]
    for city, value in city_expected.items():
        check("Q2 net GMV by city", city, value, q2.loc[city])
    check("Q3 night share", "night_order_share_pct", len(night) / len(unit.orders) * 100, results["q3_night_share"].iloc[0, 0], 1e-8)
    for row in results["q4_aov_by_daypart"].itertuples():
        check("Q4 AOV", row.day_night, daypart_expected.loc[row.day_night, "aov_gmv_inr"], row.aov_gmv_inr)
    for row in results["q5_on_time_by_daypart"].itertuples():
        expected = unit.orders.loc[unit.orders["day_night"].eq(row.day_night)].assign(
            on_time=lambda f: f["delivered_minutes"].le(f["promised_minutes"])
        )["on_time"].mean() * 100
        check("Q5 on-time rate", row.day_night, expected, row.on_time_pct, 1e-8)
    for row in results["q6_contribution_margin_by_daypart"].itertuples():
        expected = daypart_expected.loc[row.day_night]
        check("Q6 CM per order", f"{row.day_night} total", expected["contribution_margin_inr"], row.contribution_margin_inr)
        check("Q6 CM per order", f"{row.day_night} per order", expected["contribution_margin_per_order_inr"], row.contribution_margin_per_order_inr, 1e-8)
    q7 = results["q7_worst_city_night_margin"].iloc[0]
    check("Q7 worst night city", "city ranking", 0 if q7.city == worst_city["city"] else 1, 0, 0)
    check("Q7 worst night city", "margin_per_order", worst_city["contribution_margin_per_order_inr"], q7.contribution_margin_per_order_inr)
    q8 = results["q8_night_repeat_rate"].iloc[0]
    repeat_count = int(night_per_user.ge(2).sum())
    check("Q8 night repeat rate", "repeat customers", repeat_count, int(q8.repeat_customers), 0)
    check("Q8 night repeat rate", "night customers", len(night_per_user), int(q8.night_customers), 0)
    check("Q8 night repeat rate", "repeat rate pct", repeat_count / len(night_per_user) * 100, q8.night_repeat_rate_pct, 1e-8)
    for row in results["q9_refund_rate_by_daypart"].itertuples():
        check("Q9 refund rate", row.day_night, refund_rates[row.day_night], row.refund_rate_pct, 1e-8)
    check("Q10 duplicate rows", "duplicate_order_rows_removed", cleaned.quality["duplicate_order_rows_removed"], results["q10_duplicate_rows_removed"].iloc[0, 0], 0)
    check("Q11 UTC timestamps", "utc_timestamp_rows", cleaned.quality["utc_timestamp_rows"], results["q11_utc_timestamp_rows"].iloc[0, 0], 0)
    for row in results["q12_experiment_orders_per_assigned_user"].itertuples():
        expected = experiment_expected.loc[row.experiment_group]
        check("Q12 experiment", f"{row.experiment_group} assigned users", expected["assigned_users"], row.assigned_users, 0)
        check("Q12 experiment", f"{row.experiment_group} night orders", expected["total_night_orders"], row.total_night_orders, 0)
        check("Q12 experiment", f"{row.experiment_group} orders/user", expected["night_orders_per_assigned_user"], row.night_orders_per_assigned_user, 1e-10)

    checks_df = pd.DataFrame(checks)
    conn.close()
    if not checks_df["passed"].all():
        failed = checks_df.loc[~checks_df["passed"]].to_string(index=False)
        raise AssertionError("DuckDB and Python results disagree:\n" + failed)
    return checks_df, results
