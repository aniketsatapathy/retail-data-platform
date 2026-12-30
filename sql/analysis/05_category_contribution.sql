-- Category contribution (Pareto)
-- Which categories make most of our sales?

WITH by_category AS (
    SELECT p.category, SUM(f.price) AS sales, COUNT(*) AS items
    FROM warehouse.fact_order_items f
    JOIN warehouse.dim_products p ON p.product_key = f.product_key
    GROUP BY p.category
)
SELECT RANK() OVER (ORDER BY sales DESC) AS position,
       category, items, ROUND(sales) AS sales,
       ROUND(100 * sales / SUM(sales) OVER (), 1) AS share_pct,
       ROUND(100 * SUM(sales) OVER (ORDER BY sales DESC) / SUM(sales) OVER (), 1) AS running_pct
FROM by_category
ORDER BY sales DESC
LIMIT 17;
