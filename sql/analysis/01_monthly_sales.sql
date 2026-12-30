-- Monthly GMV, orders and growth
-- How are sales developing month by month?

WITH monthly AS (
    SELECT d.month_start, COUNT(*) AS orders, SUM(f.gmv) AS gmv
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
    WHERE d.is_complete_month
    GROUP BY d.month_start
)
SELECT TO_CHAR(month_start, 'YYYY-MM') AS month,
       orders,
       ROUND(gmv) AS gmv,
       ROUND(100 * (gmv / LAG(gmv) OVER (ORDER BY month_start) - 1), 1) AS growth_pct
FROM monthly
ORDER BY month_start;
