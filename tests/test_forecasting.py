from datetime import date, timedelta

import pandas as pd

from src.forecasting import forecast_night_demand
from src.unit_economics import IST


def _daily_orders(start: date, days: int) -> pd.DataFrame:
    rows = []
    next_id = 0
    for offset in range(days):
        day = start + timedelta(days=offset)
        count = 20 + day.weekday() * 3
        for _ in range(count):
            rows.append({
                "order_id": f"O{next_id}",
                "created_at_ist": pd.Timestamp(f"{day} 01:00:00", tz=IST),
                "order_date": day,
                "is_night": True,
                "city": "Bengaluru",
                "experiment_group": "control",
            })
            next_id += 1
    return pd.DataFrame(rows)


def test_four_week_forecast_has_28_days_four_week_totals_and_backtest():
    orders = _daily_orders(date(2026, 9, 28), 56)
    result = forecast_night_demand(orders, observed_night_end=date(2026, 11, 22))
    assert len(result.daily) == 28
    assert len(result.weekly) == 4
    assert result.daily.forecast_date.iloc[0] == date(2026, 11, 23)
    assert (result.daily.predicted_night_orders >= 0).all()
    assert result.backtest["backtest_days"] == 28
    assert result.backtest["selected_mae"] >= 0


def test_forecast_rejects_a_window_without_four_weeks_plus_backtest_day():
    orders = _daily_orders(date(2026, 9, 28), 20)
    try:
        forecast_night_demand(orders, observed_night_end=date(2026, 10, 17))
    except ValueError as exc:
        assert "at least four complete weeks" in str(exc)
    else:
        raise AssertionError("Expected insufficient-history error")
