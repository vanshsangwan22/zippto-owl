# ZIPPTO OWL — Night Delivery Intelligence

[![CI](https://github.com/vanshsangwan22/zippto-owl/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vanshsangwan22/zippto-owl/actions/workflows/ci.yml)

**Zippto Owl evaluates whether midnight grocery delivery creates enough customer value to cover its operating costs.** The project combines data cleaning, fully loaded order economics, user-level experiment analysis, SQL reconciliation, and a public Streamlit dashboard.

| Project resource | Link |
|---|---|
| Live dashboard | [zippto-owl-2006.streamlit.app](https://zippto-owl-2006.streamlit.app/) |
| Final report PDF (one-page CFO memo plus analysis appendix) | [reports/final_report.pdf](reports/final_report.pdf) |
| CFO decision memo | [reports/cfo_memo.md](reports/cfo_memo.md) |
| 12 business answers | [reports/business_analysis.md](reports/business_analysis.md) |
| Experiment analysis | [reports/experiment_analysis.md](reports/experiment_analysis.md) |
| Data quality report | [reports/data_quality_report.md](reports/data_quality_report.md) |
| SQL reconciliation | [reports/sql_audit.md](reports/sql_audit.md) |

## Decision and findings

**Recommendation: modify the program. End the blanket free-delivery waiver and test targeted operating changes before expanding late-night service.**

- Cleaning leaves **316,981 delivered orders** across the 16-week source period.
- Since launch, **29,343 night orders** generated **−₹751,693** contribution margin, or **−₹25.62 per order**. Day orders contributed **₹94.88 per order**.
- Night margin varies by location: **−₹5.61 per order in Bengaluru** to **−₹56.49 in Hyderabad**. Bengaluru 02:00–03:00 is the least-negative city-hour cell at **−₹4.33 per order**, but it is still below break-even.
- Free delivery lifted night orders per assigned user by **14.85%** (95% CI for the absolute difference: 0.0670–0.1262; *p* < 0.001) and lowered night contribution margin per assigned user by **₹19.55**. The descriptive weekly volume lift faded to approximately zero by week 8.
- The four-week weekday-seasonal baseline forecasts **12,156 night orders**, with a summed approximate range of **7,445–17,652** and rolling backtest WAPE of **7.15%**.

## Dashboard

The [live dashboard](https://zippto-owl-2006.streamlit.app/) has nine sections: executive overview, night versus day, city profitability, customer behaviour, experiment, forecast, Ask the Data, operations, and data quality. City, date/week, hour, day/night, and experiment group filters update the relevant views. The experiment inference table reports full-population user-level estimates, confidence intervals, p-values, and Holm-adjusted secondary p-values; descriptive views respond to the dashboard filters.

![ZIPPTO OWL executive dashboard](assets/dashboard_overview.png)

The dashboard loads the official challenge dataset automatically. A sidebar ZIP uploader is available as a fallback. The source archive is not stored in this repository.

## Dataset and definitions

The project uses the supplied [Zippto Night Owl v1.1 challenge archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip). It contains orders, customer/store/rider dimensions, experiment assignments, hourly rider costs, the cost sheet, and `questions.md`.

- **Night:** order time from 00:00 through 03:59 IST; all other hours are day.
- **Since launch:** 28 September 2026, 00:00 IST onward.
- **Order denominator:** cleaned delivered orders. Refund rows remain available for financial calculations and are linked to their original delivered order by the terminal `-R` suffix.
- **Currency:** Indian rupees (INR).

The raw archive and generated processed tables are excluded from Git. For local analysis, download the archive from the link above and place it at `data/raw/zippto_night_owl_v1.1.zip`.

## Data quality and analytical method

1. Interpret `app` timestamps as local IST and convert `legacy_pos` UTC timestamps to IST before assigning daypart.
2. Normalize observed city aliases to four canonical city names.
3. Resolve repeated order IDs only after comparing normalized business fields. Identical repeats are removed; conflicting records stop the pipeline for review.
4. Remove test events while retaining negative refund events and cancelled orders for audit.
5. Calculate net GMV as delivered GMV plus linked negative refund GMV. Calculate net revenue using the supplied 22% goods margin, discounts, and delivery fees; subtract hourly rider cost and ₹7 packaging cost per delivered order.
6. Include ₹2,300 for each enabled store-night after launch. Allocate active store-night cost across that night's delivered orders. Retain zero-order store-nights as stranded cost and allocate them across the store's observed night orders for per-order reporting.
7. Analyze experiment outcomes at assigned-user level, keeping users with zero orders in the denominator. Use Welch tests and intervals for continuous outcomes, Newcombe intervals and proportion tests for conversion, and Holm adjustment for secondary outcomes.

The data quality report records before/after counts and each fix. The DuckDB audit independently reproduces the business answers and unit economics from the same cleaned source; **29 of 29** value-level checks pass.

## Repository map

```text
app.py                       Streamlit dashboard
src/data_loader.py           Read the archive and retrieve its official public copy
src/data_cleaning.py         Normalize and validate source tables
src/unit_economics.py        Order economics and store-night cost allocation
src/business_questions.py    Reproducible calculations for all 12 questions
src/experiment.py            Assignment checks and user-level experiment analysis
src/forecasting.py           Four-week weekday-seasonal forecast and backtest
src/ask_data.py              Grounded natural-language question router
src/dashboard_data.py        Prepare dashboard tables and metrics
src/build_final_report.py    Rebuild the final PDF report
sql/                         DuckDB business-question and economics queries
tests/                       Cleaning, economics, experiment, forecast, and SQL tests
reports/                     Analysis tables, decision memo, and final report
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
cp ~/Downloads/1797833337810-zippto_night_owl_v1.1.zip data/raw/zippto_night_owl_v1.1.zip
python -m streamlit run app.py
```

The dashboard downloads the official archive automatically when no local archive is present. The copy command is optional when the public download is reachable; an uploaded ZIP also works. If your downloaded file has a different name, replace the source filename in the copy command.

To regenerate the reports and run checks:

```bash
python -m src.build_clean_data
python -m src.build_unit_economics
python -m src.build_business_answers
python -m src.build_experiment_analysis
python -m src.build_forecast
python -m src.build_sql_audit
python -m src.build_final_report
python -m pytest -q
```

The test suite has 19 checks. GitHub Actions runs the tests and compilation checks on Python 3.10 and 3.13 for pushes and pull requests to `main`.

## AI use and limitations

AI helped with planning, implementation, and documentation. The data, schemas, questions, and numerical outputs were checked against reproducible Python calculations, tests, and DuckDB reconciliation. A specific implementation mistake and its correction are documented in [reports/ai_methodology.md](reports/ai_methodology.md). Ask the Data is a constrained intent router over verified calculations, not a generative LLM.

Night store cost uses the supplied flat per-store-night rate. Pre-experiment activity is observable only from 3 August through 27 September. Weekly experiment trends are descriptive and are not separately significance-tested. The forecast uses a short history and excludes holidays, weather, and operational changes.
