import pandas as pd

from src.data_cleaning import _normalize_timestamps, clean_dataset


def _order(order_id, customer_id, created_at, source, city="Mumbai", status="DELIVERED", gmv=100.0, is_test=False):
    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "store_id": "S1",
        "rider_id": "R1",
        "city": city,
        "created_at": created_at,
        "source_system": source,
        "status": status,
        "gmv": gmv,
        "discount": 0.0,
        "delivery_fee": 15.0 if status == "DELIVERED" else 0.0,
        "promo_code": None,
        "promised_minutes": 10,
        "delivered_minutes": 9.0 if status == "DELIVERED" else None,
        "is_test": is_test,
    }


def test_timestamp_sources_normalize_to_ist_and_cross_midnight():
    frame = pd.DataFrame([
        _order("O1", "C1", "2026-09-27T18:31:00Z", "legacy_pos"),
        _order("O2", "C1", "2026-09-28 00:01:00", "app"),
    ])
    result, utc_count = _normalize_timestamps(frame)
    assert utc_count == 1
    assert result.created_at_ist.iloc[0] == result.created_at_ist.iloc[1]
    assert result.created_at_ist.iloc[0].hour == 0
    assert result.created_at_ist.iloc[0].day == 28


def test_cleaning_deduplicates_normalized_order_and_retains_linked_refund():
    orders = pd.DataFrame([
        _order("O1", "C1", "2026-09-27T18:31:00Z", "legacy_pos", city="mumbai"),
        _order("O1", "C1", "2026-09-28 00:01:00", "app", city="Mumbai"),
        _order("O1-R", "C1", "2026-09-28 00:01:00", "app", status="REFUNDED", gmv=-20.0),
        _order("TEST1", "TEST-CUSTOMER", "2026-09-28 00:02:00", "app", is_test=True),
    ])
    data = {
        "orders": orders,
        "customers": pd.DataFrame([{"customer_id": "C1", "city": "Mumbai", "signup_date": "2026-01-01"}]),
        "stores": pd.DataFrame([{"store_id": "S1", "city": "Mumbai", "night_enabled": True}]),
        "riders": pd.DataFrame([{"rider_id": "R1", "city": "Mumbai"}]),
        "experiment_assignment": pd.DataFrame([{"customer_id": "C1", "experiment_group": "control", "assigned_at": "2026-09-28"}]),
        "cost_rider_by_hour": pd.DataFrame([{"hour": h, "rider_cost_per_order": 34.0} for h in range(24)]),
    }

    result = clean_dataset(data)
    assert result.quality["duplicate_order_rows_removed"] == 1
    assert result.quality["raw_test_rows_flagged"] == 1
    assert result.quality["test_rows_removed"] == 1
    assert result.quality["cleaned_delivered_rows"] == 1
    assert result.quality["cleaned_refund_rows"] == 1
    assert result.quality["unmatched_refund_rows"] == 0
    refund = result.orders.loc[result.orders.status.eq("REFUNDED")].iloc[0]
    assert refund.refund_of_order_id == "O1"
    assert result.quality["remaining_duplicate_order_ids"] == 0
