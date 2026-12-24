-- Create an independent SQL ledger from the cleaned source tables.
-- Cleaned timestamp values are timezone-aware; always bin them explicitly in IST.

CREATE OR REPLACE TEMP VIEW refund_totals AS
SELECT
    refund_of_order_id AS order_id,
    SUM(gmv) AS refund_gmv
FROM clean_orders
WHERE status = 'REFUNDED'
GROUP BY refund_of_order_id;

CREATE OR REPLACE TEMP VIEW post_launch_delivered AS
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.city,
    d.created_at_ist,
    CAST(d.created_at_ist AT TIME ZONE 'Asia/Kolkata' AS DATE) AS order_date,
    CAST(EXTRACT(HOUR FROM d.created_at_ist AT TIME ZONE 'Asia/Kolkata') AS INTEGER) AS hour,
    CAST(EXTRACT(HOUR FROM d.created_at_ist AT TIME ZONE 'Asia/Kolkata') AS INTEGER) < 4 AS is_night,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promised_minutes,
    d.delivered_minutes,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv
FROM clean_orders d
LEFT JOIN refund_totals r USING (order_id)
WHERE d.status = 'DELIVERED'
  AND d.created_at_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30';

CREATE OR REPLACE TEMP VIEW store_night_costs AS
WITH night_dates AS (
    SELECT CAST(day_value AS DATE) AS order_date
    FROM generate_series(
        DATE '2026-09-28',
        (SELECT CAST(MAX(created_at_ist AT TIME ZONE 'Asia/Kolkata') AS DATE) FROM clean_orders),
        INTERVAL 1 DAY
    ) AS dates(day_value)
),
night_order_counts AS (
    SELECT store_id, order_date, COUNT(*) AS night_order_count
    FROM post_launch_delivered
    WHERE is_night
    GROUP BY store_id, order_date
),
all_store_nights AS (
    SELECT s.store_id, s.city, d.order_date, COALESCE(n.night_order_count, 0) AS night_order_count
    FROM stores s
    CROSS JOIN night_dates d
    LEFT JOIN night_order_counts n USING (store_id, order_date)
    WHERE s.night_enabled
),
cost_parameters AS (
    SELECT night_store_cost_per_store_per_night_inr AS fixed_cost
    FROM cost_sheet
),
zero_cost_by_store AS (
    SELECT a.store_id, SUM(c.fixed_cost) AS stranded_cost
    FROM all_store_nights a
    CROSS JOIN cost_parameters c
    WHERE a.night_order_count = 0
    GROUP BY a.store_id
),
store_order_totals AS (
    SELECT store_id, SUM(night_order_count) AS total_night_orders
    FROM all_store_nights
    GROUP BY store_id
)
SELECT
    a.store_id,
    a.city,
    a.order_date,
    a.night_order_count,
    c.fixed_cost,
    CASE WHEN a.night_order_count > 0 THEN c.fixed_cost / a.night_order_count ELSE 0.0 END AS active_cost_per_order,
    CASE WHEN t.total_night_orders > 0 THEN COALESCE(z.stranded_cost, 0.0) / t.total_night_orders ELSE 0.0 END AS stranded_cost_per_order
FROM all_store_nights a
CROSS JOIN cost_parameters c
LEFT JOIN zero_cost_by_store z USING (store_id)
LEFT JOIN store_order_totals t USING (store_id);

CREATE OR REPLACE TEMP VIEW unit_order_economics AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.city,
    o.order_date,
    o.hour,
    o.is_night,
    o.gmv,
    o.refund_gmv,
    o.gmv + o.refund_gmv AS net_gmv,
    o.discount,
    o.delivery_fee,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee + c.gross_margin_on_goods * o.refund_gmv AS net_revenue,
    rc.rider_cost_per_order AS rider_cost,
    c.packaging_cost_per_order AS packaging_cost,
    COALESCE(sc.active_cost_per_order, 0.0) AS active_store_cost,
    COALESCE(sc.stranded_cost_per_order, 0.0) AS stranded_store_cost,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee + c.gross_margin_on_goods * o.refund_gmv
        - rc.rider_cost_per_order - c.packaging_cost_per_order
        - COALESCE(sc.active_cost_per_order, 0.0)
        - COALESCE(sc.stranded_cost_per_order, 0.0) AS contribution_margin,
    o.promised_minutes,
    o.delivered_minutes
FROM post_launch_delivered o
JOIN rider_costs rc USING (hour)
CROSS JOIN cost_sheet c
LEFT JOIN store_night_costs sc
  ON o.store_id = sc.store_id
 AND o.order_date = sc.order_date
 AND o.is_night
WHERE NOT o.is_night OR EXISTS (SELECT 1 FROM stores s WHERE s.store_id = o.store_id AND s.night_enabled);

CREATE OR REPLACE TEMP VIEW unit_economics_by_daypart AS
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS day_night,
    COUNT(*) AS delivered_orders,
    SUM(gmv) AS gross_gmv_inr,
    SUM(refund_gmv) AS refund_gmv_inr,
    SUM(net_gmv) AS net_gmv_inr,
    SUM(net_revenue) AS net_revenue_inr,
    SUM(rider_cost) AS rider_cost_inr,
    SUM(packaging_cost) AS packaging_cost_inr,
    SUM(active_store_cost + stranded_store_cost) AS store_cost_inr,
    SUM(contribution_margin) AS contribution_margin_inr,
    AVG(contribution_margin) AS contribution_margin_per_order_inr,
    AVG(gmv) AS aov_gmv_inr
FROM unit_order_economics
GROUP BY day_night;
