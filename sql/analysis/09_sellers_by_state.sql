-- Sellers and buyers by state
-- Do sellers sit where the buyers are?

WITH sold AS (
    SELECT s.state, SUM(f.price) AS sales, COUNT(DISTINCT s.seller_key) AS sellers
    FROM warehouse.fact_order_items f JOIN warehouse.dim_sellers s ON s.seller_key = f.seller_key
    GROUP BY s.state
), bought AS (
    SELECT g.state, SUM(f.price) AS sales
    FROM warehouse.fact_order_items f JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key
    GROUP BY g.state
)
SELECT COALESCE(sold.state, bought.state) AS state,
       COALESCE(sellers, 0) AS sellers,
       ROUND(100 * COALESCE(sold.sales, 0) / SUM(sold.sales) OVER (), 1) AS sold_from_pct,
       ROUND(100 * COALESCE(bought.sales, 0) / SUM(bought.sales) OVER (), 1) AS bought_from_pct
FROM sold FULL JOIN bought ON bought.state = sold.state
ORDER BY bought_from_pct DESC
LIMIT 8;
