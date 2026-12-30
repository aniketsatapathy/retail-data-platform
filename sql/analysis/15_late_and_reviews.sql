-- Late delivery and review scores
-- Do customers punish late delivery?

WITH scores AS (
    SELECT order_id, AVG(score) AS score FROM warehouse.fact_reviews GROUP BY order_id
), timed AS (
    SELECT f.order_id, dd.full_date - e.full_date AS days_after_promise
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_date dd ON dd.date_key = f.delivered_date_key
    JOIN warehouse.dim_date e  ON e.date_key = f.estimated_date_key
    WHERE f.is_late IS NOT NULL
)
SELECT CASE WHEN days_after_promise <= 0 THEN '1. on time'
            WHEN days_after_promise <= 3 THEN '2. 1 to 3 days late'
            WHEN days_after_promise <= 7 THEN '3. 4 to 7 days late'
            ELSE '4. more than 7 days late' END AS arrival,
       COUNT(*) AS reviewed_orders,
       ROUND(AVG(score), 2) AS average_score,
       ROUND(100.0 * COUNT(*) FILTER (WHERE score <= 2) / COUNT(*), 1) AS low_score_pct
FROM timed JOIN scores USING (order_id)
GROUP BY 1
ORDER BY 1;
