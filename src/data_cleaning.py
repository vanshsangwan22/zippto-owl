"""Data-quality checks and conservative cleaning for Zippto source tables."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}
CANONICAL_CITIES = {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
KNOWN_STATUSES = {"DELIVERED", "REFUNDED", "CANCELLED"}
IST = "Asia/Kolkata"


@dataclass
class CleaningResult:
    orders: pd.DataFrame
    customers: pd.DataFrame
    stores: pd.DataFrame
    riders: pd.DataFrame
    assignments: pd.DataFrame
    cost_rider_by_hour: pd.DataFrame
    quality: dict


def _normalize_timestamps(orders: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Interpret app timestamps as IST and legacy_pos Z timestamps as UTC."""
    result = orders.copy()
    result["created_at_ist"] = pd.Series(
        pd.NaT, index=result.index, dtype=f"datetime64[ns, {IST}]"
    )
    utc_mask = result["created_at"].astype("string").str.endswith("Z", na=False)
    app_mask = result["source_system"].eq("app")
    legacy_mask = result["source_system"].eq("legacy_pos")
    if (utc_mask != legacy_mask).any():
        raise ValueError("Timestamp suffix and source_system disagree; inspect source data before cleaning")

    app_times = pd.to_datetime(result.loc[app_mask, "created_at"], errors="coerce")
    if app_times.isna().any():
        raise ValueError("Unparseable app timestamps found")
    result.loc[app_mask, "created_at_ist"] = app_times.dt.tz_localize(IST)

    utc_times = pd.to_datetime(result.loc[legacy_mask, "created_at"], errors="coerce", utc=True)
    if utc_times.isna().any():
        raise ValueError("Unparseable legacy_pos timestamps found")
    result.loc[legacy_mask, "created_at_ist"] = utc_times.dt.tz_convert(IST)
    return result, int(utc_mask.sum())


def clean_dataset(data: dict) -> CleaningResult:
    """Normalize known source issues and retain refunds as separate financial rows.

    Repeated order IDs are removed only after checking all non-source-system,
    non-raw-city, normalized business fields are identical within each ID.
    """
    raw = data["orders"].copy()
    raw_rows = len(raw)
    raw_exact_duplicates = int(raw.duplicated().sum())
    normalized, utc_rows = _normalize_timestamps(raw)

    city_clean = normalized["city"].astype("string").str.strip().str.lower().map(CITY_MAP)
    unknown_city = city_clean.isna()
    if unknown_city.any():
        values = sorted(normalized.loc[unknown_city, "city"].dropna().astype(str).unique())
        raise ValueError(f"Unrecognized order city values: {values}")
    city_changed = normalized["city"].ne(city_clean)
    normalized["city"] = city_clean

    unknown_status = ~normalized["status"].isin(KNOWN_STATUSES)
    if unknown_status.any():
        raise ValueError("Unknown order statuses found: " + str(sorted(normalized.loc[unknown_status, "status"].unique())))

    required_order_fields = ["order_id", "customer_id", "store_id", "rider_id", "created_at_ist", "city", "status", "gmv"]
    invalid_required = normalized[required_order_fields].isna().any(axis=1)
    if invalid_required.any():
        raise ValueError(f"{int(invalid_required.sum())} orders have missing required business fields")

    # These fields identify the same business event after timezone and city normalization.
    comparable = [c for c in normalized.columns if c not in {"created_at", "source_system"}]
    conflicts = normalized.groupby("order_id", dropna=False)[comparable].nunique(dropna=False).gt(1).any(axis=1)
    if conflicts.any():
        examples = conflicts[conflicts].index[:10].tolist()
        raise ValueError(f"Conflicting records share order_id; refusing to drop them: {examples}")

    duplicate_order_rows = int(normalized["order_id"].duplicated().sum())
    deduplicated = normalized.drop_duplicates("order_id", keep="first").copy()

    test_mask = deduplicated["is_test"].astype(bool)
    test_rows_removed = int(test_mask.sum())
    cleaned = deduplicated.loc[~test_mask].copy()

    # A refund order ID is its delivered order ID with a terminal -R suffix.
    refund_mask = cleaned["status"].eq("REFUNDED")
    if not cleaned.loc[refund_mask, "order_id"].str.endswith("-R").all():
        raise ValueError("Refund rows do not consistently use the documented -R order_id suffix")
    cleaned["refund_of_order_id"] = pd.NA
    cleaned.loc[refund_mask, "refund_of_order_id"] = cleaned.loc[refund_mask, "order_id"].str.removesuffix("-R")
    delivered_ids = set(cleaned.loc[cleaned["status"].eq("DELIVERED"), "order_id"])
    unmatched_refunds = ~cleaned.loc[refund_mask, "refund_of_order_id"].isin(delivered_ids)
    if unmatched_refunds.any():
        raise ValueError(f"{int(unmatched_refunds.sum())} refund rows have no delivered order")

    customers = data["customers"].copy()
    customers["city"] = customers["city"].astype("string").str.strip().str.lower().map(CITY_MAP)
    stores = data["stores"].copy()
    stores["city"] = stores["city"].astype("string").str.strip().str.lower().map(CITY_MAP)
    riders = data["riders"].copy()
    riders["city"] = riders["city"].astype("string").str.strip().str.lower().map(CITY_MAP)

    if not set(customers["city"].dropna()).issubset(CANONICAL_CITIES):
        raise ValueError("Customer dimension contains unknown city values")
    if not set(stores["city"].dropna()).issubset(CANONICAL_CITIES):
        raise ValueError("Store dimension contains unknown city values")
    if not set(riders["city"].dropna()).issubset(CANONICAL_CITIES):
        raise ValueError("Rider dimension contains unknown city values")

    missing_customer = ~cleaned["customer_id"].isin(customers["customer_id"])
    if missing_customer.any():
        raise ValueError(f"Non-test orders reference {int(missing_customer.sum())} unknown customers")
    if customers["customer_id"].duplicated().any() or data["experiment_assignment"]["customer_id"].duplicated().any():
        raise ValueError("Customer and assignment keys must be unique")

    cleaned = cleaned.sort_values(["created_at_ist", "order_id"], kind="stable").reset_index(drop=True)
    quality = {
        "raw_rows": raw_rows,
        "exact_duplicate_rows_detected": raw_exact_duplicates,
        "duplicate_order_rows_removed": duplicate_order_rows,
        "utc_timestamp_rows": utc_rows,
        "city_rows_normalized": int(city_changed.sum()),
        "raw_test_rows_flagged": int(raw["is_test"].astype(bool).sum()),
        "test_rows_removed": test_rows_removed,
        "invalid_required_rows": int(invalid_required.sum()),
        "unknown_city_rows": int(unknown_city.sum()),
        "unknown_status_rows": int(unknown_status.sum()),
        "rows_after_dedup_and_test_removal": len(cleaned),
        "cleaned_delivered_rows": int(cleaned["status"].eq("DELIVERED").sum()),
        "cleaned_refund_rows": int(refund_mask.sum()),
        "cleaned_cancelled_rows": int(cleaned["status"].eq("CANCELLED").sum()),
        "unmatched_refund_rows": int(unmatched_refunds.sum()),
        "remaining_duplicate_order_ids": int(cleaned["order_id"].duplicated().sum()),
        "remaining_missing_customer_matches": int((~cleaned["customer_id"].isin(customers["customer_id"])).sum()),
    }
    return CleaningResult(
        orders=cleaned,
        customers=customers,
        stores=stores,
        riders=riders,
        assignments=data["experiment_assignment"].copy(),
        cost_rider_by_hour=data["cost_rider_by_hour"].copy(),
        quality=quality,
    )
