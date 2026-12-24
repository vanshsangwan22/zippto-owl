# Data quality report

Generated from the supplied v1.1 archive by `python -m src.build_clean_data`.
Raw source files are read directly from the ZIP and are not modified.

- Raw order rows: **340,249**
- Clean order-event rows after de-duplication and test removal: **335,647**
- Raw rows flagged as tests: **917** (900 unique test events removed after de-duplication)
- Clean delivered rows: **316,981**
- Refund rows retained for financial calculations: **10,005**
- Cancelled rows retained for audit: **8,661**

| Issue | Rows affected | Fix applied | Rows remaining |
|---|---:|---|---:|
| Exact duplicate rows | 1,133 | Detected exact repeats; included in order_id deduplication | 0 |
| Duplicate business order rows | 3,702 | Kept one record per order_id after confirming normalized payloads match | 0 |
| Inconsistent city values | 102,359 | Mapped observed spelling/case variants to canonical city names | 0 |
| UTC timestamps | 102,224 | Converted legacy_pos UTC timestamps to Asia/Kolkata; app timestamps localized as IST | 0 |
| Test order rows | 917 | Removed is_test=true events after de-duplication (900 unique events) | 0 |
| Invalid required fields | 0 | None found; pipeline stops if required fields are missing | 0 |
| Unknown city values | 0 | None found; pipeline stops on unrecognized city values | 0 |
| Unknown statuses | 0 | None found; pipeline stops on unrecognized statuses | 0 |
| Unmatched refund rows | 0 | Refund -R IDs linked to delivered base order IDs; all matched | 0 |

## Cleaning decisions

- Timestamps from `app` are naive local IST values. Timestamps from `legacy_pos` carry a `Z` suffix and are converted from UTC to IST.
- City aliases are normalized with an explicit mapping based on the observed dataset values.
- Duplicate resolution uses `order_id` after verifying that all normalized business fields agree within each ID. Conflicting IDs stop the pipeline for review.
- Test rows are removed. Refund rows remain as negative financial events and are linked to delivered orders by removing the terminal `-R` suffix.
- Cancelled rows remain in the cleaned audit table but are excluded from delivered-order analyses.

The cleaned outputs are local files under `data/processed/` and are excluded from Git.
