from datetime import date

import pandas as pd

from src.dashboard_filters import apply_filters


def test_all_shared_dashboard_filters_intersect_correctly():
    frame = pd.DataFrame([
        {"city": "Mumbai", "order_date": date(2026, 10, 1), "week_start": date(2026, 9, 28), "hour_band": "00:00–01:00", "day_night": "Night", "experiment_group": "free_delivery"},
        {"city": "Mumbai", "order_date": date(2026, 10, 2), "week_start": date(2026, 9, 28), "hour_band": "12:00–13:00", "day_night": "Day", "experiment_group": "control"},
        {"city": "Bengaluru", "order_date": date(2026, 10, 1), "week_start": date(2026, 9, 28), "hour_band": "00:00–01:00", "day_night": "Night", "experiment_group": "free_delivery"},
    ])
    result = apply_filters(
        frame,
        cities=["Mumbai"],
        date_range=(date(2026, 10, 1), date(2026, 10, 2)),
        weeks=[date(2026, 9, 28)],
        hour_band="00:00–01:00",
        day_night="Night",
        experiment_group="free_delivery",
    )
    assert len(result) == 1
    assert result.iloc[0]["city"] == "Mumbai"
    assert result.iloc[0]["experiment_group"] == "free_delivery"
