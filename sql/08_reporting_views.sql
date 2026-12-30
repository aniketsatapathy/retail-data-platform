-- Views for Tableau. Each joins one fact to its dimensions, so its grain is the
-- fact's grain and totals cannot be multiplied by a wrong join.
-- Do not join these views to each other in Tableau.

CREATE OR REPLACE VIEW reporting.orders AS        -- one row per order
SELECT f.order_id, d.full_date AS purchase_date, d.month_start AS purchase_month, d.is_complete_month,
       f.status, f.status = 'canceled' AS is_canceled,
       g.state, g.city, g.latitude, g.longitude, c.customer_unique_id,
       f.item_count, f.item_value, f.freight_value, f.gmv, f.payment_value,
       f.delivery_days, f.is_late, f.has_date_issue,
       CASE WHEN f.status = 'delivered' THEN dd.full_date - d.full_date END AS actual_calendar_days,
       e.full_date - d.full_date AS estimated_calendar_days
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d       ON d.date_key = f.purchase_date_key
JOIN warehouse.dim_date e       ON e.date_key = f.estimated_date_key
LEFT JOIN warehouse.dim_date dd ON dd.date_key = f.delivered_date_key
JOIN warehouse.dim_geography g  ON g.geography_key = f.geography_key
JOIN warehouse.dim_customers c  ON c.customer_key = f.customer_key;

CREATE OR REPLACE VIEW reporting.order_items AS   -- one row per item line
SELECT f.order_id, f.order_item_id, d.full_date AS purchase_date, d.month_start AS purchase_month,
       d.is_complete_month, p.product_id, INITCAP(REPLACE(p.category, '_', ' ')) AS category,
       s.seller_id, s.state AS seller_state, s.city AS seller_city, g.state AS customer_state,
       f.price, f.freight_value, f.gmv
FROM warehouse.fact_order_items f
JOIN warehouse.dim_date d      ON d.date_key = f.purchase_date_key
JOIN warehouse.dim_products p  ON p.product_key = f.product_key
JOIN warehouse.dim_sellers s   ON s.seller_key = f.seller_key
JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key;

CREATE OR REPLACE VIEW reporting.payments AS      -- one row per payment
SELECT f.order_id, f.payment_sequential, d.full_date AS purchase_date, d.month_start AS purchase_month,
       d.is_complete_month, f.payment_type, f.installments, f.payment_value, g.state
FROM warehouse.fact_payments f
JOIN warehouse.dim_date d      ON d.date_key = f.purchase_date_key
JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key;
