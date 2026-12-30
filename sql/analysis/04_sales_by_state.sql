-- Sales by state
-- Where do our customers buy from?

SELECT g.state,
       COUNT(*) AS orders,
       ROUND(SUM(f.gmv)) AS gmv,
       ROUND(100 * SUM(f.gmv) / SUM(SUM(f.gmv)) OVER (), 1) AS share_pct,
       ROUND(SUM(f.gmv) / NULLIF(COUNT(*) FILTER (WHERE f.item_count > 0), 0), 2) AS average_order_value
FROM warehouse.fact_orders f
JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key
GROUP BY g.state
ORDER BY gmv DESC
LIMIT 10;
