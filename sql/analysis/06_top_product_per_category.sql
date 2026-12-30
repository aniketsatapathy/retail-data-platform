-- Best product in each top category
-- What is the best seller inside each leading category?

WITH ranked AS (
    SELECT p.category, p.product_id, SUM(f.price) AS sales, COUNT(*) AS items,
           SUM(SUM(f.price)) OVER (PARTITION BY p.category) AS category_sales,
           ROW_NUMBER() OVER (PARTITION BY p.category ORDER BY SUM(f.price) DESC, p.product_id) AS position
    FROM warehouse.fact_order_items f
    JOIN warehouse.dim_products p ON p.product_key = f.product_key
    GROUP BY p.category, p.product_id
)
SELECT category, LEFT(product_id, 8) AS product, items, ROUND(sales) AS sales,
       ROUND(100 * sales / category_sales, 1) AS share_of_category_pct
FROM ranked
WHERE position = 1
ORDER BY category_sales DESC
LIMIT 8;
