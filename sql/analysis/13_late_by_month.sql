-- Late deliveries by purchase month
-- When did delivery performance break down?

WITH monthly AS (
    SELECT d.month_start, COUNT(f.is_late) AS delivered, SUM(f.is_late::INT) AS late
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
    WHERE d.is_complete_month
    GROUP BY d.month_start
)
SELECT TO_CHAR(month_start, 'YYYY-MM') AS month, delivered, late,
       ROUND(100.0 * late / delivered, 1) AS late_pct,
       ROUND(100.0 * SUM(late) OVER recent / SUM(delivered) OVER recent, 1) AS three_month_late_pct
FROM monthly
WINDOW recent AS (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY month_start;
