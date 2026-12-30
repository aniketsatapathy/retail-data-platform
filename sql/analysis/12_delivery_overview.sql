-- Delivery promise against reality
-- Do we deliver when we say we will?

SELECT COUNT(*) AS delivered_orders,
       ROUND(AVG(delivery_days), 1) AS average_days,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY delivery_days) AS median_days,
       ROUND(AVG(e.full_date - p.full_date), 1) AS average_promised_days,
       ROUND(AVG(e.full_date - d.full_date), 1) AS average_days_early,
       ROUND(100 * AVG(is_late::INT), 2) AS late_pct
FROM warehouse.fact_orders f
JOIN warehouse.dim_date p ON p.date_key = f.purchase_date_key
JOIN warehouse.dim_date d ON d.date_key = f.delivered_date_key
JOIN warehouse.dim_date e ON e.date_key = f.estimated_date_key
WHERE f.is_late IS NOT NULL;
