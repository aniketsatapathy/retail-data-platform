-- Same months, year on year
-- Is growth real, or only a seasonal effect?

SELECT d.month, MIN(d.month_name) AS month_name,
       ROUND(SUM(f.gmv) FILTER (WHERE d.year = 2017)) AS gmv_2017,
       ROUND(SUM(f.gmv) FILTER (WHERE d.year = 2018)) AS gmv_2018,
       ROUND(100 * (SUM(f.gmv) FILTER (WHERE d.year = 2018)
                  / SUM(f.gmv) FILTER (WHERE d.year = 2017) - 1), 1) AS growth_pct
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
WHERE d.is_complete_month AND d.month <= 8
GROUP BY d.month
ORDER BY d.month;
