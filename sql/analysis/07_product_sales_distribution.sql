-- How many products sell only once?
-- Is the range made of steady sellers or one-off sales?

WITH per_product AS (
    SELECT product_key, COUNT(*) AS items, SUM(price) AS sales
    FROM warehouse.fact_order_items
    GROUP BY product_key
)
SELECT CASE WHEN items = 1 THEN '1 item'
            WHEN items <= 5 THEN '2 to 5'
            WHEN items <= 20 THEN '6 to 20'
            ELSE 'more than 20' END AS items_sold,
       COUNT(*) AS products,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS products_pct,
       ROUND(100 * SUM(sales) / SUM(SUM(sales)) OVER (), 1) AS sales_pct
FROM per_product
GROUP BY 1
ORDER BY MIN(items);
