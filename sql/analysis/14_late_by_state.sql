-- Delivery performance by state
-- Which states get the worst service?

SELECT g.state, COUNT(*) AS delivered,
       ROUND(AVG(f.delivery_days), 1) AS average_days,
       ROUND(100 * AVG(f.is_late::INT), 1) AS late_pct,
       SUM(f.is_late::INT) AS late_orders
FROM warehouse.fact_orders f
JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key
WHERE f.is_late IS NOT NULL
GROUP BY g.state
HAVING COUNT(*) >= 500
ORDER BY late_pct DESC
LIMIT 10;
