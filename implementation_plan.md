# Zippto Owl — Phase 1 Inspection and Implementation Plan

## Phase 1 inspection status

The supplied archive `/Users/vansh/Downloads/1797833337810-zippto_night_owl_v1.1.zip` is available and is suitable for the requested project. It contains the dataset and `questions.md`. The original archive is outside this repository and has not been modified.

### Archive inventory

| File | Rows / format | Columns or contents |
|---|---:|---|
| `orders.csv` | 340,249 rows | `order_id`, `customer_id`, `store_id`, `rider_id`, `city`, `created_at`, `source_system`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, `is_test` |
| `customers.csv` | 42,000 rows | `customer_id`, `city`, `signup_date` |
| `stores.csv` | 28 rows | `store_id`, `city`, `night_enabled` |
| `riders.csv` | 240 rows | `rider_id`, `city` |
| `experiment_assignment.csv` | 42,000 rows | `customer_id`, `experiment_group`, `assigned_at` |
| `cost_rider_by_hour.csv` | 24 rows | `hour`, `rider_cost_per_order` |
| `cost_sheet.json` | JSON | Goods margin 22%; packaging INR 7/order; night store INR 2,300/store/night; net-revenue and store-cost notes |
| `questions.md` | Markdown | Definitions and all 12 required business questions |
| `README.md` | Markdown | Dataset description and stated data issues |

### Verified structure and relationships

- Orders span 3 August through 23 November 2026, matching 16 weeks of coverage. The source has 321,328 delivered, 10,128 refunded, and 8,793 cancelled rows before cleaning; 917 rows are marked as tests.
- There are four canonical cities. Raw order city values include 13 spelling/case variants, while customers, stores, and riders use the four canonical spellings.
- All 102,224 `legacy_pos` order timestamps end in `Z` and are UTC-stamped; all 238,025 `app` timestamps are naive local timestamps. Both formats must be normalized to IST before applying day/night and launch cutoffs.
- There are 1,133 exact duplicate rows. Repeated `order_id` values also include cross-source versions whose timestamp/city formatting differs, so duplicate handling must use business keys and normalized values rather than only exact-row equality.
- Refund rows have negative GMV and IDs suffixed with `-R`. Removing that suffix links every refund row (10,128 rows, 10,005 unique refunded orders) to a delivered order ID. Refund rows must be retained for financial calculations and excluded from the delivered-order denominator.
- All 42,000 customer IDs match between the customer and experiment-assignment tables. The groups have 21,098 free-delivery and 20,902 control assignments, all dated 28 September 2026.
- All order store and rider IDs match their dimensions. The 917 order rows with unmatched customer IDs are all marked test orders, supporting removal of those test records.
- Each city has seven stores, four night-enabled and three not night-enabled. The hourly rider cost table covers all hours; cost is INR 58 for 00:00–03:00, INR 42 for 04:00–05:00 and 22:00–23:00, and INR 34 for 06:00–21:00.

### Phase 1 conclusion

The data package has the required ingredients for data cleaning, unit economics, all 12 business questions, experiment analysis, and the planned dashboard. The notable implementation detail is that refund rows link through the `-R` suffix, rather than sharing the delivered row's exact `order_id`. Preserve raw data and verify duplicate resolution after timestamp normalization in the cleaning phase.

## Implementation plan

### Phase 1 — Source data inventory (blocked on source files)

1. Place the supplied dataset ZIP and `questions.md` in the project workspace (or provide their paths).
2. List the archive contents before extracting; extract only the supplied project data into a local, ignored data directory.
3. Read `questions.md` and compare its question wording with the build prompt.
4. For every CSV, report row count, column names, inferred types, null counts, distinct-key candidates, date ranges, and sample values.
5. Map relationships among orders, users, assignments, refunds, rider costs, packaging costs, and store-night costs based only on observed keys and values.
6. Record unresolved ambiguities and request a decision only when the evidence cannot settle them.

### Phase 2 — Data quality and reproducible cleaning

1. Profile duplicate records, city labels, timestamp formats/timezones, test orders, missing values, invalid records, and negative/refund rows.
2. Define and document order-level and refund handling after inspecting the actual schemas.
3. Preserve raw files; write cleaned analytical data separately.
4. Apply the stated business definitions: IST night window 00:00–04:00 and launch start 28 September 2026 00:00 IST, after validating available timestamp coverage.
5. Produce a row-count reconciliation and data-quality report with issue counts and fixes.

### Phase 3 — Metrics and unit economics

1. Implement auditable order, GMV, net GMV, revenue, refund, delivery, and customer metrics.
2. Join the actual cost tables at their documented grains and validate join cardinality.
3. Allocate night store operating costs across store-nights, including zero-order store-nights; report both total store-night contribution and per-delivered-order contribution.
4. Analyze contribution margin by day/night, hour, city, and relevant operating-cost bands.
5. Reconcile headline metrics against independent SQL/Python calculations.

### Phase 4 — Business questions and experiment

1. Save the exact 12 business questions with the SQL or Python calculation used for each answer and a plain-language interpretation.
2. Validate experiment assignment coverage, group balance, city balance, pre-period activity if present, and inconsistent/missing assignments.
3. Calculate outcomes at the assigned-user level, with confidence intervals and tests suited to each metric's distribution.
4. Compare outcomes by experiment week to assess novelty and sustainability.
5. Report uncertainty and avoid causal claims beyond what randomization and data quality support.

### Phase 5 — Dashboard and reporting

1. Build the Streamlit experience only after the analytical tables and metrics are validated.
2. Add the requested city, date/week, hour, day/night, and experiment filters with consistent KPI definitions.
3. Create decision-focused views for executive overview, unit economics, cities/hours, customers, experiment, operations, and data quality.
4. Write the CFO memo and project documentation from verified outputs only.
5. Add bonus features only after mandatory calculations and dashboard behavior are complete.

### Phase 6 — Validation and delivery

1. Add focused tests for cleaning, metric formulas, cost allocation, experiment statistics, and filter behavior.
2. Run the app locally and validate deployment configuration.
3. Check documentation links and ensure raw data and sensitive information are excluded from Git.
4. Commit each completed, tested milestone with a concise message; do not create empty or backdated commits.

## Immediate next step

Phase 1 inspection is complete. The next phase can begin with data-quality profiling and documented cleaning rules. Do not calculate or publish business findings until cleaning and financial joins have been implemented and validated.
