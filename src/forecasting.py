"""Transparent weekday-seasonal forecast for daily night-order demand."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from scipy import stats

from src.unit_economics import LAUNCH

TRAINING_WEEKS = 4
FORECAST_DAYS = 28


@dataclass
class ForecastResult:
    daily: pd.DataFrame
    weekly: pd.DataFrame
    backtest: dict


def _weekday_mean(values: pd.Series, target_date: date, history_weeks: int = TRAINING_WEEKS) -> np.ndarray:
    matching = values.loc[values.index < target_date]
    matching = matching.loc[[day.weekday() == target_date.weekday() for day in matching.index]].tail(history_weeks)
    return matching.to_numpy(dtype=float)


def _predict(values: pd.Series, target_date: date) -> tuple[float, float, float]:
    history = _weekday_mean(values, target_date)
    if len(history) < 2:
        raise ValueError(f"Not enough same-weekday history to forecast {target_date}")
    mean = float(np.mean(history))
    std = float(np.std(history, ddof=1))
    # Approximate single-day prediction interval under a stable weekday-level normal model.
    critical = float(stats.t.ppf(0.975, len(history) - 1))
    half_width = critical * std * np.sqrt(1 + 1 / len(history))
    return mean, max(0.0, mean - half_width), max(0.0, mean + half_width)


def forecast_night_demand(
    orders: pd.DataFrame,
    start_date: date | None = None,
    end_date: date | None = None,
    observed_night_end: date | None = None,
    cities: list[str] | None = None,
    experiment_group: str = "All groups",
) -> ForecastResult:
    """Forecast the next 28 complete night windows using recent weekday means.

    The rolling-origin backtest compares a trailing four-same-weekday mean with
    a last-week same-weekday seasonal-naive benchmark. The lower-MAE method is
    selected. Prediction ranges are approximate per-day t intervals under a
    stable weekday-level normal-error assumption.
    """
    frame = orders.copy()
    frame = frame.loc[frame["created_at_ist"].ge(LAUNCH) & frame["is_night"]]
    if cities:
        frame = frame.loc[frame["city"].isin(cities)]
    if experiment_group != "All groups":
        frame = frame.loc[frame["experiment_group"].eq(experiment_group)]
    if frame.empty and (start_date is None or end_date is None):
        raise ValueError("No night orders available for the selected forecast filters")

    launch_date = LAUNCH.date()
    available_end = observed_night_end or (frame["order_date"].max() if not frame.empty else None)
    if available_end is None:
        raise ValueError("No complete night observation window is available")
    start = max(launch_date, start_date or launch_date)
    end = min(end_date or available_end, available_end)
    if end < start:
        raise ValueError("Selected forecast window ends before night delivery launch")
    daily_index = pd.date_range(start, end, freq="D").date
    daily = frame.groupby("order_date").size().reindex(daily_index, fill_value=0).astype(float)
    if len(daily) < TRAINING_WEEKS * 7 + 1:
        raise ValueError("Forecast requires at least four complete weeks plus one backtest day")

    # Rolling-origin forecasts use only values preceding each target date.
    test_dates = daily.index[TRAINING_WEEKS * 7:]
    actual = daily.loc[test_dates].to_numpy(dtype=float)
    weekday_mean_predictions = np.array([np.mean(_weekday_mean(daily, d)) for d in test_dates])
    seasonal_naive_predictions = np.array([float(daily.loc[d - timedelta(days=7)]) for d in test_dates])
    mean_mae = float(np.mean(np.abs(actual - weekday_mean_predictions)))
    naive_mae = float(np.mean(np.abs(actual - seasonal_naive_predictions)))
    selected_method = "trailing four-same-weekday mean" if mean_mae <= naive_mae else "last-week same-weekday"
    chosen_predictions = weekday_mean_predictions if mean_mae <= naive_mae else seasonal_naive_predictions
    selected_mae = min(mean_mae, naive_mae)
    wape = float(np.abs(actual - chosen_predictions).sum() / actual.sum() * 100) if actual.sum() else np.nan
    backtest = {
        "method": selected_method,
        "backtest_days": int(len(test_dates)),
        "weekday_mean_mae": mean_mae,
        "seasonal_naive_mae": naive_mae,
        "selected_mae": selected_mae,
        "selected_wape_pct": wape,
        "training_start": str(start),
        "training_end": str(end),
        "forecast_start": str(end + timedelta(days=1)),
        "forecast_end": str(end + timedelta(days=FORECAST_DAYS)),
    }

    future_dates = pd.date_range(end + timedelta(days=1), end + timedelta(days=FORECAST_DAYS), freq="D").date
    rows = []
    recursive_history = daily.copy()
    residual_std = float(np.std(actual - chosen_predictions, ddof=1)) if len(actual) > 1 else 0.0
    residual_critical = float(stats.t.ppf(0.975, len(actual) - 1)) if len(actual) > 1 else 1.96
    for target in future_dates:
        if selected_method == "last-week same-weekday":
            point = float(recursive_history.loc[target - timedelta(days=7)])
            half_width = residual_critical * residual_std
            low, high = max(0.0, point - half_width), max(0.0, point + half_width)
        else:
            point, low, high = _predict(daily, target)
        rows.append({"forecast_date": target, "predicted_night_orders": point, "lower_95_approx": low, "upper_95_approx": high})
        recursive_history.loc[target] = point
    daily_forecast = pd.DataFrame(rows)
    daily_forecast["forecast_week"] = ((pd.to_datetime(daily_forecast["forecast_date"]) - pd.Timestamp(future_dates[0])).dt.days // 7 + 1)
    weekly = daily_forecast.groupby("forecast_week", as_index=False).agg(
        forecast_start=("forecast_date", "min"),
        forecast_end=("forecast_date", "max"),
        predicted_night_orders=("predicted_night_orders", "sum"),
        lower_95_approx=("lower_95_approx", "sum"),
        upper_95_approx=("upper_95_approx", "sum"),
    )
    return ForecastResult(daily_forecast, weekly, backtest)
