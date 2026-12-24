# AI methodology and verification

AI assistance was used during development to organize the analysis plan, draft data-cleaning and metric code, structure the experiment analysis, and build the Streamlit interface. The dataset, schemas, and question wording were inspected directly before those implementations were written.

The Ask the Data feature is intentionally a constrained natural-language intent router over verified calculations, not a generative LLM. It displays the calculation and scope for supported questions and gives a clear refusal when the request is outside its answer catalogue.

Calculations were checked against the supplied field definitions, the experiment assignment grain, key and row-count reconciliations, explicit unit tests, and generated output tables. The full test suite passed before each analytical milestone was committed. The dashboard was also run with Streamlit's app test harness against the supplied local archive.

One AI-generated implementation mistake was caught during execution: the first refund join attempted to drop `refund_of_order_id` after a merge, but the cleaned delivered table already had a column with that name. The code raised a `KeyError` before producing a report. I inspected the merge inputs, removed the unused left-side link column before joining the refund totals, reran the unit-economics pipeline, and added a regression test for linked refunds.

AI-generated summaries were not treated as evidence. The numerical claims in the reports are produced by the repository's Python calculations and are reproducible from the supplied ZIP.
