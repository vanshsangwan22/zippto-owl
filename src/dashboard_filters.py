"""Consistent application of the dashboard's shared interactive filters."""

from __future__ import annotations

import pandas as pd


def apply_filters(frame, cities, date_range, weeks, hour_band, day_night, experiment_group):
    result = frame
    if cities:
        result = result.loc[result["city"].isin(cities)]
    if date_range and len(date_range) == 2:
        result = result.loc[result["order_date"].between(date_range[0], date_range[1])]
    if weeks:
        result = result.loc[result["week_start"].isin(weeks)]
    if hour_band != "All hours":
        result = result.loc[result["hour_band"].eq(hour_band)]
    if day_night != "All dayparts":
        result = result.loc[result["day_night"].eq(day_night)]
    if experiment_group != "All groups":
        result = result.loc[result["experiment_group"].eq(experiment_group)]
    return result.copy()
