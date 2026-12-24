# Zippto Owl — Phase 1 Inspection and Implementation Plan

## Phase 1 inspection status

The project workspace was empty at inspection time. No Git repository, source files, dataset, or `questions.md` file were present.

I searched the workspace, the Codex attachment directory, and the user's Desktop and Downloads folders for ZIP files and `questions.md`. The ZIP files found were unrelated (Airbnb project files, images, a document, and a face-recognition dataset). No Zippto dataset was found. Because the source data is unavailable, its tables, columns, row counts, data types, relationships, costs, and experiment assignments cannot yet be inspected. No data-derived assumptions or findings have been made.

### Files available

| Location | Contents | Relevance |
|---|---|---|
| Project workspace | Empty | Target repository |
| User-provided pasted prompt | Build requirements and business questions | Project specification |
| Desktop and Downloads ZIP files | Unrelated projects and media | No Zippto data identified |
| `questions.md` | Not found | Required source for exact question validation |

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

## Immediate dependency

Phase 1 cannot be completed until the actual Zippto dataset ZIP and `questions.md` are available. Please provide those files or their exact paths. Once present, the next step is to inspect the archive and all source tables before implementing cleaning or analysis.
