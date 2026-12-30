-- Cancellation trend
-- Are cancellations growing?

SELECT d.year || ' Q' || d.quarter AS quarter, COUNT(*) AS orders,
       COUNT(*) FILTER (WHERE f.status = 'canceled') AS canceled,
       ROUND(100.0 * COUNT(*) FILTER (WHERE f.status = 'canceled') / COUNT(*), 2) AS canceled_pct,
       COUNT(*) FILTER (WHERE f.status = 'unavailable') AS unavailable,
       ROUND(100.0 * COUNT(*) FILTER (WHERE f.status = 'unavailable') / COUNT(*), 2) AS unavailable_pct
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
WHERE d.is_complete_month
GROUP BY d.year, d.quarter
ORDER BY d.year, d.quarter;
