-- Each named query is executed independently by src/sql_audit.py.

-- query: q1_delivered_all_period
SELECT COUNT(*) AS delivered_orders
FROM clean_orders
WHERE status = 'DELIVERED';

-- query: q2_net_gmv_by_city
SELECT city, SUM(net_gmv) AS net_gmv_inr
FROM unit_order_economics
GROUP BY city
ORDER BY net_gmv_inr DESC;

-- query: q3_night_share
SELECT 100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*) AS night_order_share_pct
FROM unit_order_economics;

-- query: q4_aov_by_daypart
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS day_night,
       AVG(gmv) AS aov_gmv_inr
FROM unit_order_economics
GROUP BY day_night;

-- query: q5_on_time_by_daypart
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS day_night,
       100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM unit_order_economics
GROUP BY day_night;

-- query: q6_contribution_margin_by_daypart
SELECT day_night, delivered_orders, store_cost_inr, contribution_margin_inr, contribution_margin_per_order_inr
FROM unit_economics_by_daypart;

-- query: q7_worst_city_night_margin
SELECT city, AVG(contribution_margin) AS contribution_margin_per_order_inr
FROM unit_order_economics
WHERE is_night
GROUP BY city
ORDER BY contribution_margin_per_order_inr ASC
LIMIT 1;

-- query: q8_night_repeat_rate
WITH customer_nights AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM unit_order_economics
    WHERE is_night
    GROUP BY customer_id
)
SELECT 100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*) AS night_repeat_rate_pct,
       COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
       COUNT(*) AS night_customers
FROM customer_nights;

-- query: q9_refund_rate_by_daypart
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS day_night,
       100.0 * ABS(SUM(refund_gmv)) / SUM(gmv) AS refund_rate_pct
FROM unit_order_economics
GROUP BY day_night;

-- query: q10_duplicate_rows_removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- query: q11_utc_timestamp_rows
SELECT COUNT(*) AS utc_timestamp_rows
FROM raw_orders
WHERE ends_with(created_at, 'Z');

-- query: q12_experiment_orders_per_assigned_user
WITH user_nights AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM unit_order_economics
    WHERE is_night
    GROUP BY customer_id
)
SELECT a.experiment_group,
       COUNT(*) AS assigned_users,
       SUM(COALESCE(n.night_orders, 0)) AS total_night_orders,
       AVG(COALESCE(n.night_orders, 0)) AS night_orders_per_assigned_user
FROM assignments a
LEFT JOIN user_nights n USING (customer_id)
GROUP BY a.experiment_group;
