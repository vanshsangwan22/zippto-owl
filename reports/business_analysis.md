# Answers to the 12 business questions

Generated from the supplied `questions.md`, cleaned source tables, and reproducible Python calculations.
Run `python -m src.build_business_answers` to regenerate this report. Currency is INR.

| # | Exact question | Final answer | Python calculation | Interpretation |
|---:|---|---|---|---|
| 1 | How many **delivered orders** are there after cleaning (all 16 weeks)? | 316,981 delivered orders | `cleaned.orders[status == 'DELIVERED'].shape[0]` | This is the all-period delivered-order count after duplicate and test-order handling. |
| 2 | What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities. | Bengaluru: ₹32,123,771.74; Mumbai: ₹29,164,027.49; Gurugram: ₹17,017,372.66; Hyderabad: ₹16,815,852.52 | `unit_economics.orders.groupby('city').net_gmv.sum().sort_values(ascending=False)` | Net GMV adds linked negative refund rows back to each delivered order and ranks cities high to low. |
| 3 | What **share of orders** since launch are night orders (%)? | 16.89% (29,343 of 173,726 delivered orders) | `100 * count(is_night) / count(all delivered orders since launch)` | Night orders are defined as 00:00–03:59 IST; the denominator is all delivered orders since launch. |
| 4 | What is the **average order value** (GMV) of night orders and of day orders since launch? | Night ₹475.08; day ₹575.30 | `unit_economics.orders.groupby('day_night').gmv.mean()` | AOV uses delivered-order GMV before refunds, as the question specifies GMV. |
| 5 | What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch? | Night 80.31%; day 66.58% | `100 * mean(delivered_minutes <= promised_minutes) grouped by day_night` | An order is on time when delivered minutes are less than or equal to promised minutes. |
| 6 | What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | Night ₹-25.62; day ₹94.88 | `unit_economics.day_night.contribution_margin_inr / delivered_orders` | Night margin includes all modeled night-enabled store-nights, including zero-order nights. |
| 7 | Which **city** has the most negative contribution margin per night order? | Hyderabad (₹-56.49 per night order) | `city_day_night[day_night == 'Night'].sort_values('contribution_margin_per_order_inr').iloc[0]` | The result is the lowest, and therefore most negative, fully loaded city night margin per delivered order. |
| 8 | What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more? | 85.72% (7,687 of 8,968 night customers) | `100 * count(customers with >=2 night orders) / count(customers with >=1 night order)` | This is a customer-level repeat rate among customers with at least one post-launch night order. |
| 9 | What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch? | Night 2.72%; day 1.81% | `100 * abs(sum(linked refund GMV)) / sum(delivered GMV), grouped by original order day_night` | Refund amounts are attributed to their original delivered order, so refunds are not classified by the refund row's timestamp. |
| 10 | How many **duplicate order rows** did you remove? | 3,702 rows | `quality['duplicate_order_rows_removed'] after normalized order_id conflict checks` | This includes exact row copies and cross-source duplicates that become identical after timestamp and city normalization. |
| 11 | How many **raw rows** have timestamps stamped in UTC? | 102,224 rows | `count(orders.created_at ending in 'Z') before timestamp conversion` | These are legacy_pos rows stamped in UTC and converted to IST for analysis. |
| 12 | Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift? | Free delivery: 15,754 night orders / 21,098 users = 0.7467; control: 13,589 / 20,902 = 0.6501; lift 14.85% | `mean(post-launch delivered night orders per assigned user), with zero-order users retained; lift = (free/control - 1) * 100` | This is the descriptive user-level difference. Statistical significance and confidence intervals are handled in the experiment phase. |

## Reproducibility notes

- Cleaning and source profiling are implemented in `src/data_cleaning.py`.
- Contribution margin and complete store-night cost allocation are implemented in `src/unit_economics.py`.
- These answers are descriptive. Question 12 does not claim statistical significance; user-level inference and uncertainty are reported in the experiment analysis phase.
