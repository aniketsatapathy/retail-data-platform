-- Seller concentration
-- How dependent are we on a few sellers?

WITH per_seller AS (
    SELECT seller_key, SUM(price) AS sales, COUNT(DISTINCT order_id) AS orders
    FROM warehouse.fact_order_items
    GROUP BY seller_key
), grouped AS (
    SELECT *, NTILE(10) OVER (ORDER BY sales DESC) AS decile FROM per_seller
)
SELECT decile, COUNT(*) AS sellers, ROUND(SUM(sales)) AS sales,
       ROUND(100 * SUM(sales) / SUM(SUM(sales)) OVER (), 1) AS share_pct,
       ROUND(100 * MAX(sales) / SUM(SUM(sales)) OVER (), 2) AS largest_seller_pct
FROM grouped
GROUP BY decile
ORDER BY decile;
