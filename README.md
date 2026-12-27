# Zippto Owl — Night Delivery Intelligence

[![CI](https://github.com/vanshsangwan22/zippto-owl/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vanshsangwan22/zippto-owl/actions/workflows/ci.yml)

Zippto Owl evaluates whether midnight grocery delivery creates enough customer value to cover its operating costs. It combines data-quality cleaning, order-level unit economics, customer behaviour, and a randomized free-delivery experiment in a filterable Streamlit dashboard.

## Business problem

Zippto launched delivery from midnight to 4 AM in four cities and waived delivery fees for a randomly assigned half of customers. Finance and Growth disagreed about whether the service was losing money or building customer habits. This project measures both sides using the supplied 16-week dataset.

## Verified findings

- **316,981** delivered orders remain after cleaning across all 16 weeks.
- Since launch, night delivery produced **29,343 orders** and contribution margin of **−₹25.62 per night order**. Day orders contributed **₹94.88 per order**.
- Night contribution margin per order ranges from **−₹5.61 in Bengaluru** to **−₹56.49 in Hyderabad**. Bengaluru 02:00–03:00 is the least-negative city-hour cell at **−₹4.33 per order**, and still does not break even.
- Free delivery lifted night orders per assigned user by **14.85%** (95% CI for the absolute difference: 0.0670–0.1262 orders; *p* < 0.001), but lowered night contribution margin by **₹19.55 per assigned user**. The descriptive weekly lift declined to approximately zero by week 8.
- The four-week weekday-seasonal baseline forecasts **12,156 night orders**, with an approximate conservative range of **7,445–17,652**; rolling backtest WAPE is 7.15%.
- The CFO memo recommends modifying the program, ending the blanket waiver, and testing targeted operating changes before expansion.

Detailed results: [12 business answers](reports/business_analysis.md), [unit economics](reports/unit_economics.md), [experiment analysis](reports/experiment_analysis.md), and [CFO memo](reports/cfo_memo.md).
The compiled submission is [final_report.pdf](reports/final_report.pdf).

## Dashboard

![ZIPPTO OWL executive dashboard](assets/dashboard_overview.png)

The dashboard has executive, night/day, city, customer, experiment, forecast, Ask the Data, operations, and data-quality sections. City, date/week, hour band, day/night, and experiment group filters update the relevant views. The ZIP uploader lets a deployed instance load the challenge file without placing it in Git.

## Technology

- Python 3.10+
- Pandas and NumPy for data preparation and calculations
- DuckDB SQL for an independent audit of the business answers and unit economics
- SciPy and Statsmodels for experiment inference
- Plotly for interactive charts
- Streamlit for the dashboard
- ReportLab for the reproducible final PDF report
- pytest for focused calculation and filter tests

## Dataset

The competition archive contains `orders.csv`, customer/store/rider dimensions, experiment assignments, rider-hour and store costs, and `questions.md`. The archive is intentionally excluded from Git. It is available from the [official challenge dataset link](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip). The dashboard downloads this archive automatically when needed; a viewer can also upload a copy in the sidebar. For local analysis, place it at:

```text
data/raw/zippto_night_owl_v1.1.zip
```

Raw files are read without modification; generated cleaned tables are stored under the ignored `data/processed/` directory.

## Cleaning and analytical methodology

1. Interpret `app` timestamps as local IST and convert `legacy_pos` UTC timestamps to IST.
2. Normalize observed city spelling and case variants to four canonical city names.
3. Check repeated `order_id` records after normalization; remove a repeated business event only when its normalized payload matches. Stop for review when records conflict.
4. Remove test events. Keep negative refund rows and link them to delivered orders using the terminal `-R` suffix.
5. Use 00:00–03:59 IST as night and 28 September 2026 onward as the launch period.
6. Calculate net revenue as 22% of GMV after discounts plus delivery fees, with linked refund adjustments. Subtract the supplied hourly rider cost and ₹7 packaging cost per delivered order.
7. Include ₹2,300 for every enabled store-night after launch. Divide active store-night cost across that night's delivered orders; retain zero-order nights as stranded cost and allocate those costs over the store's observed night orders for reporting.
8. Analyze the free-delivery experiment at assigned-user level, retaining zero-order users. Use Welch intervals/tests for continuous outcomes, Newcombe intervals and proportion tests for conversion, and Holm adjustment for secondary outcomes.

See [data quality report](reports/data_quality_report.md) for row counts and issue handling.

## Architecture

```text
app.py                       Streamlit dashboard
src/data_loader.py           Read required archive files
src/data_cleaning.py         Normalize and validate source tables
src/unit_economics.py        Build order economics and store-night allocations
src/business_questions.py    Reproducible calculations for the 12 questions
src/experiment.py            Assignment checks and user-level experiment analysis
src/forecasting.py           Four-week weekday-seasonal demand forecast and backtest
src/ask_data.py              Constrained natural-language question router
src/dashboard_data.py        Prepare filtered dashboard tables
src/build_final_report.py    Rebuild the submission PDF from verified results
sql/                         DuckDB business-question and unit-economics queries
tests/                       Cleaning, economics, experiment, and filter checks
reports/                     Verified outputs and executive memo
assets/                      Dashboard screenshot
```

## Run locally

```bash
git clone https://github.com/vanshsangwan22/zippto-owl.git
cd zippto-owl
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data/raw
cp /path/to/zippto_night_owl_v1.1.zip data/raw/zippto_night_owl_v1.1.zip
python -m src.build_clean_data
python -m src.build_unit_economics
python -m src.build_business_answers
python -m src.build_experiment_analysis
python -m src.build_forecast
python -m src.build_sql_audit
python -m src.build_final_report
python -m streamlit run app.py
```

On macOS, when the ZIP is in Downloads, the copy command is:

```bash
cp ~/Downloads/zippto_night_owl_v1.1.zip data/raw/zippto_night_owl_v1.1.zip
```

To run checks:

```bash
python -m pytest -q
```

## Deployment

The app is deployed on Streamlit Community Cloud. It loads the challenge archive from the official public dataset URL and keeps a sidebar uploader as a fallback. The archive is not bundled with the repository.

**Public dashboard:** [zippto-owl-2006.streamlit.app](https://zippto-owl-2006.streamlit.app/)

## Limitations and future improvements

- Night store cost is supplied as a flat per-store-night rate; actual store-level costs could change city and hour rankings.
- Pre-experiment activity is observable only from 3 August through 27 September; earlier customer history is unavailable.
- The experiment includes eight complete post-launch weeks. Weekly novelty comparisons are descriptive and are not separately significance-tested.
- The forecast uses a short history and omits holidays, weather, and operational changes.
- Ask the Data uses explicit intent rules rather than a generative language model; it answers supported metrics and refuses unsupported questions.
- Future work: add richer forecast regressors and a broader verified question catalogue.

The DuckDB audit is an independent implementation over the same cleaned inputs, not an independent source-data check. Its latest reconciliation is in [sql_audit.md](reports/sql_audit.md); all 29 value-level checks passed.

## AI methodology

See [AI methodology and verification](reports/ai_methodology.md) for the development tasks assisted by AI, the checks applied, and a specific implementation mistake caught and corrected during testing.
