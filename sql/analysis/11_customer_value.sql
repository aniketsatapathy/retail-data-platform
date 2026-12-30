-- Customer value, by group
-- How unequal is spending between customers?

WITH per_person AS (
    SELECT c.customer_unique_id, COUNT(*) AS orders, SUM(f.gmv) AS gmv
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_customers c ON c.customer_key = f.customer_key
    WHERE f.status = 'delivered'
    GROUP BY c.customer_unique_id
), grouped AS (
    SELECT *, NTILE(5) OVER (ORDER BY gmv DESC) AS spending_group FROM per_person
)
SELECT spending_group, COUNT(*) AS people,
       ROUND(AVG(gmv), 2) AS average_gmv, ROUND(MIN(gmv), 2) AS lowest_gmv,
       ROUND(100 * SUM(gmv) / SUM(SUM(gmv)) OVER (), 1) AS gmv_pct
FROM grouped
GROUP BY spending_group
ORDER BY spending_group;
