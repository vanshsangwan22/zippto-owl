"""A constrained, data-grounded natural-language query assistant."""

from __future__ import annotations

import re

import pandas as pd


SUGGESTED_QUESTIONS = [
    "How many delivered orders are in the current filters?",
    "What is net GMV by city?",
    "What share of orders are at night?",
    "What is the night and day contribution margin per order?",
    "Which city has the most negative night margin?",
    "What is the night repeat rate?",
    "What is the free delivery experiment lift?",
    "What is the four-week night demand forecast?",
    "How many UTC timestamp rows were converted?",
]


def _money(value: float) -> str:
    return f"₹{value:,.2f}"


def _experiment_answer(model: dict) -> dict:
    metrics = model["experiment"].metrics.set_index("metric")
    row = metrics.loc["night_orders"]
    margin = metrics.loc["night_contribution_margin"]
    p_value = "p < 0.001" if row["p_value"] < 0.001 else f"p = {row['p_value']:.3f}"
    return {
        "answer": (
            f"Free delivery averaged {row['free_mean']:.4f} delivered night orders per assigned user versus "
            f"{row['control_mean']:.4f} in control: {row['relative_lift_pct']:.2f}% lift "
            f"(95% CI for the absolute difference {row['difference_ci_low']:.4f} to {row['difference_ci_high']:.4f}; {p_value}). "
            f"Night contribution margin per assigned user was {_money(margin['free_mean'])} in free delivery and {_money(margin['control_mean'])} in control."
        ),
        "calculation": "reports/experiment_analysis.md: user-level intention-to-treat mean night orders and Welch confidence interval",
        "scope": "Full assigned-user experiment; zero-order assigned users included. Dashboard filters do not alter this inference.",
        "table": None,
    }


def answer_question(question: str, orders: pd.DataFrame, model: dict) -> dict:
    """Answer supported questions from filtered rows or verified global reports.

    This assistant uses explicit intent rules and existing calculations. It does
    not generate unsupported numerical answers or call an external LLM.
    """
    q = re.sub(r"[^a-z0-9% ]+", " ", question.lower()).strip()
    if not q:
        return {"answer": "Enter a question about a verified Zippto metric.", "calculation": "No calculation run.", "scope": "", "table": None}

    if any(term in q for term in ["today", "yesterday", "this week", "last week", "this month", "last month"]):
        return {
            "answer": "I don’t interpret relative date phrases yet. Set the dashboard Date range or Week starts filter, then ask the question again.",
            "calculation": "No calculation run because the requested time window was not resolved.",
            "scope": "",
            "table": None,
        }

    if any(term in q for term in ["experiment", "free delivery", "control group", "lift per assigned", "assigned user"]):
        if "city" in q or "week" in q or any(city in q for city in ["bengaluru", "mumbai", "gurugram", "hyderabad"]):
            return {
                "answer": "I only have a verified full-population experiment estimate, not a city-specific or week-specific significance result. See the experiment report for the descriptive weekly trend.",
                "calculation": "No subgroup inference run; the available randomized estimate is the full assigned-user comparison.",
                "scope": "",
                "table": None,
            }
        return _experiment_answer(model)

    if "forecast" in q or ("next" in q and "night" in q):
        if "city" in q or any(city in q for city in ["bengaluru", "mumbai", "gurugram", "hyderabad"]):
            return {
                "answer": "I only have a verified full-population forecast. Use the Forecast tab's City filter for a city-specific baseline.",
                "calculation": "No city-specific forecast answer was generated.",
                "scope": "",
                "table": None,
            }
        forecast = model["forecast"]
        total = forecast.weekly[["predicted_night_orders", "lower_95_approx", "upper_95_approx"]].sum()
        return {
            "answer": f"The four-week forecast is {total['predicted_night_orders']:,.0f} delivered night orders, with a conservative summed approximate range of {total['lower_95_approx']:,.0f}–{total['upper_95_approx']:,.0f}.",
            "calculation": f"{forecast.backtest['method']}; 28 daily forecasts summed across four weeks",
            "scope": f"Forecast horizon {forecast.backtest['forecast_start']} to {forecast.backtest['forecast_end']}; backtest MAE {forecast.backtest['selected_mae']:.1f}/day.",
            "table": forecast.weekly,
        }

    if "duplicate" in q:
        value = model["quality"]["duplicate_order_rows_removed"]
        return {"answer": f"{value:,} duplicate business order rows were removed.", "calculation": "quality['duplicate_order_rows_removed'] after normalized order_id validation", "scope": "Raw dataset; not affected by dashboard filters.", "table": None}
    if "utc" in q or "timestamp" in q:
        value = model["quality"]["utc_timestamp_rows"]
        return {"answer": f"{value:,} raw rows carried UTC timestamps and were converted to IST.", "calculation": "count(raw created_at values ending in Z)", "scope": "Raw dataset; not affected by dashboard filters.", "table": None}

    if orders.empty:
        return {"answer": "There are no matching rows in the current filters, so I can’t calculate that metric for this scope.", "calculation": "Current filter result contains 0 delivered orders.", "scope": "Current dashboard filters.", "table": None}

    if "city" in q and ("net gmv" in q or "gmv by" in q):
        metric = "net_gmv" if "net gmv" in q else "gmv"
        field = "net_gmv_inr" if metric == "net_gmv" else "gross_gmv_inr"
        table = orders.groupby("city", as_index=False).agg(**{field: (metric, "sum")}, delivered_orders=("order_id", "size")).sort_values(field, ascending=False)
        answer = "; ".join(f"{getattr(r, 'city')}: {_money(getattr(r, field))}" for r in table.itertuples())
        return {"answer": answer, "calculation": f"current_orders.groupby('city').{metric}.sum().sort_values(ascending=False)", "scope": "Current dashboard filters.", "table": table}

    if "worst" in q or "most negative" in q:
        night = orders.loc[orders["is_night"]]
        if night.empty:
            return {"answer": "No night orders match the current filters.", "calculation": "current_orders[current_orders.is_night]", "scope": "Current dashboard filters.", "table": None}
        table = night.groupby("city", as_index=False).agg(orders=("order_id", "size"), contribution_margin=("contribution_margin", "sum"))
        table["cm_per_order"] = table["contribution_margin"] / table["orders"]
        table = table.sort_values("cm_per_order")
        row = table.iloc[0]
        return {"answer": f"{row['city']} has the most negative night contribution margin at {_money(row['cm_per_order'])} per order.", "calculation": "night order contribution margin summed by city and divided by night order count", "scope": "Current dashboard filters; city with lowest night CM/order.", "table": table}

    if "refund" in q and ("rate" in q or "percent" in q or "%" in q):
        rows = []
        for label, frame in orders.groupby("day_night"):
            gmv = frame["gmv"].sum()
            refund = frame["refund_gmv"].sum()
            rows.append({"day_night": label, "gross_gmv_inr": gmv, "refund_gmv_inr": refund, "refund_rate_pct": abs(refund) / gmv * 100 if gmv else 0.0})
        table = pd.DataFrame(rows)
        answer = "; ".join(f"{r.day_night}: {r.refund_rate_pct:.2f}%" for r in table.itertuples())
        return {"answer": answer, "calculation": "100 * abs(sum(refund_gmv)) / sum(gmv), grouped by original order day_night", "scope": "Current dashboard filters.", "table": table}

    if "repeat" in q or "returning" in q:
        night = orders.loc[orders["is_night"]]
        counts = night.groupby("customer_id").size()
        if counts.empty:
            return {"answer": "No night customers match the current filters.", "calculation": "night_orders.groupby('customer_id').size()", "scope": "Current dashboard filters.", "table": None}
        repeat = counts.ge(2).sum() / len(counts) * 100
        return {"answer": f"Night repeat rate is {repeat:.2f}% ({int(counts.ge(2).sum()):,} of {len(counts):,} night customers).", "calculation": "100 * count(customers with >=2 night orders) / count(customers with >=1 night order)", "scope": "Current dashboard filters.", "table": None}

    if "on time" in q or "on-time" in question.lower() or "on time" in question.lower():
        table = orders.assign(on_time=orders["delivered_minutes"].le(orders["promised_minutes"])).groupby("day_night", as_index=False).agg(on_time_pct=("on_time", lambda x: x.mean() * 100))
        answer = "; ".join(f"{r.day_night}: {r.on_time_pct:.2f}%" for r in table.itertuples())
        return {"answer": answer, "calculation": "100 * mean(delivered_minutes <= promised_minutes), grouped by day_night", "scope": "Current dashboard filters.", "table": table}

    if "contribution margin" in q or "margin per order" in q:
        table = orders.groupby("day_night", as_index=False).agg(orders=("order_id", "size"), contribution_margin=("contribution_margin", "sum"))
        table["cm_per_order"] = table["contribution_margin"] / table["orders"]
        answer = "; ".join(f"{r.day_night}: {_money(r.cm_per_order)} per order" for r in table.itertuples())
        return {"answer": answer, "calculation": "sum(contribution_margin) / delivered_orders, grouped by day_night", "scope": "Current dashboard filters; night store costs included after launch.", "table": table}

    if "aov" in q or "average order value" in q or "average gmv" in q:
        table = orders.groupby("day_night", as_index=False).agg(aov_gmv_inr=("gmv", "mean"), delivered_orders=("order_id", "size"))
        answer = "; ".join(f"{r.day_night}: {_money(r.aov_gmv_inr)}" for r in table.itertuples())
        return {"answer": answer, "calculation": "mean(delivered-order GMV), grouped by day_night", "scope": "Current dashboard filters.", "table": table}

    if "share" in q and "night" in q or "percent" in q and "night" in q:
        share = orders["is_night"].mean() * 100
        return {"answer": f"Night orders are {share:.2f}% of the delivered orders in the current scope ({int(orders['is_night'].sum()):,} of {len(orders):,}).", "calculation": "100 * mean(is_night)", "scope": "Current dashboard filters.", "table": None}

    if "how many" in q or "order count" in q or "number of orders" in q or "delivered orders" in q:
        if "night" in q:
            count = int(orders["is_night"].sum())
            label = "delivered night orders"
        else:
            count = len(orders)
            label = "delivered orders"
        return {"answer": f"There are {count:,} {label} in the current scope.", "calculation": "count(filtered delivered order rows)", "scope": "Current dashboard filters.", "table": None}

    if "net gmv" in q or "total gmv" in q:
        value = float(orders["net_gmv"].sum())
        return {"answer": f"Net GMV is {_money(value)} in the current scope.", "calculation": "sum(gmv + linked refund_gmv)", "scope": "Current dashboard filters.", "table": None}

    return {
        "answer": "I can’t answer that from the verified Zippto calculations. Try asking about order counts, net GMV, AOV, on-time delivery, night repeat rate, refund rate, contribution margin, experiment lift, the forecast, duplicate rows, or UTC timestamps.",
        "calculation": "No supported calculation matched this question; no number was generated.",
        "scope": "",
        "table": None,
    }
