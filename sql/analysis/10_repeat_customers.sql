-- Repeat purchase behaviour
-- How many customers come back?

WITH per_person AS (
    SELECT c.customer_unique_id, COUNT(*) AS orders, SUM(f.gmv) AS gmv
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_customers c ON c.customer_key = f.customer_key
    GROUP BY c.customer_unique_id
)
SELECT CASE WHEN orders >= 3 THEN '3 or more' ELSE orders::TEXT END AS orders_placed,
       COUNT(*) AS people,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS people_pct,
       ROUND(100 * SUM(gmv) / SUM(SUM(gmv)) OVER (), 2) AS gmv_pct
FROM per_person
GROUP BY 1
ORDER BY 1;
