"""Reproducible calculations for the 12 supplied Zippto business questions."""

from __future__ import annotations

import re

import pandas as pd


def parse_business_questions(markdown: str) -> dict[int, str]:
    """Read numbered question wording from the supplied questions.md file."""
    questions = {}
    for number, wording in re.findall(r"(?m)^(\d+)\.\s+(.+)$", markdown):
        questions[int(number)] = wording.strip()
    if set(questions) != set(range(1, 13)):
        raise ValueError(f"Expected questions 1 through 12; found {sorted(questions)}")
    return questions


def user_level_night_orders(assignments: pd.DataFrame, night_orders: pd.DataFrame) -> pd.DataFrame:
    """Return one row per assigned user, retaining people with zero night orders."""
    counts = night_orders.groupby("customer_id").size().rename("night_orders")
    result = assignments[["customer_id", "experiment_group"]].join(counts, on="customer_id")
    result["night_orders"] = result["night_orders"].fillna(0).astype(int)
    return result


def calculate_business_answers(cleaned, unit_economics, experiment_assignment, quality: dict, questions: dict[int, str]) -> list[dict]:
    """Return all answers with calculation notes and interpretation text."""
    orders_all = cleaned.orders
    delivered_all = orders_all.loc[orders_all["status"].eq("DELIVERED")].copy()
    since = unit_economics.orders.copy()
    night = since.loc[since["is_night"]]
    day = since.loc[~since["is_night"]]

    city_net = since.groupby("city", as_index=False).agg(
        net_gmv_inr=("net_gmv", "sum"),
        delivered_orders=("order_id", "size"),
    ).sort_values("net_gmv_inr", ascending=False)
    night_share = len(night) / len(since) * 100
    on_time = since.assign(on_time=since["delivered_minutes"].le(since["promised_minutes"]))
    on_time_pct = on_time.groupby("day_night")["on_time"].mean().mul(100)
    cm = unit_economics.day_night.set_index("day_night")
    city_night = unit_economics.city_day_night.loc[
        unit_economics.city_day_night["day_night"].eq("Night")
    ].sort_values("contribution_margin_per_order_inr")
    night_per_customer = night.groupby("customer_id").size()
    repeat_customers = int(night_per_customer.ge(2).sum())
    refund_rates = pd.DataFrame({
        "gross_gmv": [night["gmv"].sum(), day["gmv"].sum()],
        "refund_gmv": [night["refund_gmv"].sum(), day["refund_gmv"].sum()],
    }, index=["Night", "Day"])
    refund_rates["rate"] = refund_rates["refund_gmv"].abs().div(refund_rates["gross_gmv"]).mul(100)

    assignments = experiment_assignment[["customer_id", "experiment_group"]].copy()
    user_level = user_level_night_orders(assignments, night)
    experiment = user_level.groupby("experiment_group").agg(
        assigned_users=("customer_id", "nunique"),
        total_night_orders=("night_orders", "sum"),
        night_orders_per_assigned_user=("night_orders", "mean"),
    )
    free = experiment.loc["free_delivery", "night_orders_per_assigned_user"]
    control = experiment.loc["control", "night_orders_per_assigned_user"]
    lift = (free / control - 1) * 100

    def entry(number: int, answer: str, calculation: str, interpretation: str) -> dict:
        return {
            "number": number,
            "question": questions[number],
            "answer": answer,
            "calculation": calculation,
            "interpretation": interpretation,
        }

    city_answer = "; ".join(f"{r.city}: ₹{r.net_gmv_inr:,.2f}" for r in city_net.itertuples())
    return [
        entry(1, f"{len(delivered_all):,} delivered orders", "cleaned.orders[status == 'DELIVERED'].shape[0]", "This is the all-period delivered-order count after duplicate and test-order handling."),
        entry(2, city_answer, "unit_economics.orders.groupby('city').net_gmv.sum().sort_values(ascending=False)", "Net GMV adds linked negative refund rows back to each delivered order and ranks cities high to low."),
        entry(3, f"{night_share:.2f}% ({len(night):,} of {len(since):,} delivered orders)", "100 * count(is_night) / count(all delivered orders since launch)", "Night orders are defined as 00:00–03:59 IST; the denominator is all delivered orders since launch."),
        entry(4, f"Night ₹{night['gmv'].mean():,.2f}; day ₹{day['gmv'].mean():,.2f}", "unit_economics.orders.groupby('day_night').gmv.mean()", "AOV uses delivered-order GMV before refunds, as the question specifies GMV."),
        entry(5, f"Night {on_time_pct['Night']:.2f}%; day {on_time_pct['Day']:.2f}%", "100 * mean(delivered_minutes <= promised_minutes) grouped by day_night", "An order is on time when delivered minutes are less than or equal to promised minutes."),
        entry(6, f"Night ₹{cm.loc['Night', 'contribution_margin_per_order_inr']:,.2f}; day ₹{cm.loc['Day', 'contribution_margin_per_order_inr']:,.2f}", "unit_economics.day_night.contribution_margin_inr / delivered_orders", "Night margin includes all modeled night-enabled store-nights, including zero-order nights."),
        entry(7, f"{city_night.iloc[0]['city']} (₹{city_night.iloc[0]['contribution_margin_per_order_inr']:,.2f} per night order)", "city_day_night[day_night == 'Night'].sort_values('contribution_margin_per_order_inr').iloc[0]", "The result is the lowest, and therefore most negative, fully loaded city night margin per delivered order."),
        entry(8, f"{repeat_customers / len(night_per_customer) * 100:.2f}% ({repeat_customers:,} of {len(night_per_customer):,} night customers)", "100 * count(customers with >=2 night orders) / count(customers with >=1 night order)", "This is a customer-level repeat rate among customers with at least one post-launch night order."),
        entry(9, f"Night {refund_rates.loc['Night', 'rate']:.2f}%; day {refund_rates.loc['Day', 'rate']:.2f}%", "100 * abs(sum(linked refund GMV)) / sum(delivered GMV), grouped by original order day_night", "Refund amounts are attributed to their original delivered order, so refunds are not classified by the refund row's timestamp."),
        entry(10, f"{quality['duplicate_order_rows_removed']:,} rows", "quality['duplicate_order_rows_removed'] after normalized order_id conflict checks", "This includes exact row copies and cross-source duplicates that become identical after timestamp and city normalization."),
        entry(11, f"{quality['utc_timestamp_rows']:,} rows", "count(orders.created_at ending in 'Z') before timestamp conversion", "These are legacy_pos rows stamped in UTC and converted to IST for analysis."),
        entry(12, f"Free delivery: {int(experiment.loc['free_delivery', 'total_night_orders']):,} night orders / {int(experiment.loc['free_delivery', 'assigned_users']):,} users = {free:.4f}; control: {int(experiment.loc['control', 'total_night_orders']):,} / {int(experiment.loc['control', 'assigned_users']):,} = {control:.4f}; lift {lift:.2f}%", "mean(post-launch delivered night orders per assigned user), with zero-order users retained; lift = (free/control - 1) * 100", "This is the descriptive user-level difference. Statistical significance and confidence intervals are handled in the experiment phase."),
    ]
