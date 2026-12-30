-- Each line compares two numbers that must be equal: staging = warehouse,
-- counting only what had happened by the end of the batch window.
WITH loaded AS (
    SELECT o.order_id, o.customer_id
    FROM staging.orders o CROSS JOIN batch_window w
    WHERE o.purchased_at <= w.to_time
), items AS (
    SELECT i.* FROM staging.order_items i JOIN loaded USING (order_id)
), payments AS (
    SELECT p.* FROM staging.order_payments p JOIN loaded USING (order_id)
), reviews AS (
    SELECT r.* FROM staging.order_reviews r JOIN loaded USING (order_id) CROSS JOIN batch_window w
    WHERE r.answered_at <= w.to_time
)
SELECT 'orders' AS check_name,
       (SELECT COUNT(*) FROM loaded) AS expected,
       (SELECT COUNT(*) FROM warehouse.fact_orders) AS actual
UNION ALL SELECT 'order items', (SELECT COUNT(*) FROM items), (SELECT COUNT(*) FROM warehouse.fact_order_items)
UNION ALL SELECT 'payments', (SELECT COUNT(*) FROM payments), (SELECT COUNT(*) FROM warehouse.fact_payments)
UNION ALL SELECT 'reviews', (SELECT COUNT(*) FROM reviews), (SELECT COUNT(*) FROM warehouse.fact_reviews)
UNION ALL SELECT 'people',
       (SELECT COUNT(DISTINCT c.customer_unique_id) FROM loaded JOIN staging.customers c USING (customer_id)),
       (SELECT COUNT(*) FROM warehouse.dim_customers WHERE is_current AND customer_key <> -1)
UNION ALL SELECT 'GMV, from fact_order_items',
       (SELECT COALESCE(SUM(price + freight), 0) FROM items),
       (SELECT COALESCE(SUM(gmv), 0) FROM warehouse.fact_order_items)
UNION ALL SELECT 'GMV, from fact_orders',
       (SELECT COALESCE(SUM(price + freight), 0) FROM items),
       (SELECT COALESCE(SUM(gmv), 0) FROM warehouse.fact_orders)
UNION ALL SELECT 'payment value, from fact_payments',
       (SELECT COALESCE(SUM(payment_value), 0) FROM payments),
       (SELECT COALESCE(SUM(payment_value), 0) FROM warehouse.fact_payments)
UNION ALL SELECT 'payment value, from fact_orders',
       (SELECT COALESCE(SUM(payment_value), 0) FROM payments),
       (SELECT COALESCE(SUM(payment_value), 0) FROM warehouse.fact_orders);
