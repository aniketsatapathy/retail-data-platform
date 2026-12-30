-- Four sales figures that are not the same
-- What exactly do we mean by "sales"?

SELECT ROUND(SUM(item_value), 2)                               AS product_revenue,
       ROUND(SUM(gmv), 2)                                      AS gmv,
       ROUND(SUM(payment_value), 2)                            AS payment_value,
       ROUND(SUM(gmv) FILTER (WHERE status = 'delivered'), 2)  AS delivered_gmv,
       ROUND(SUM(gmv) / NULLIF(COUNT(*) FILTER (WHERE item_count > 0), 0), 2) AS average_order_value
FROM warehouse.fact_orders;
