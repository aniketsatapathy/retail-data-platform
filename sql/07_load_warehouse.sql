-- Staging to warehouse. Runs after 06_extract_batch.sql, in the same transaction,
-- and loads only the orders in batch_orders.
--
-- Every table uses an upsert: INSERT, and ON CONFLICT (the row exists) UPDATE.
-- The final WHERE skips rows that have not changed, so a rerun changes nothing
-- and existing surrogate keys stay the same.
-- Dimensions load first, because facts look up their keys.

-- ---------- dim_date ----------
INSERT INTO warehouse.dim_date
SELECT TO_CHAR(d, 'YYYYMMDD')::INTEGER, d::DATE,
       EXTRACT(YEAR FROM d), EXTRACT(QUARTER FROM d), EXTRACT(MONTH FROM d),
       TO_CHAR(d, 'FMMonth'), DATE_TRUNC('month', d)::DATE,
       EXTRACT(ISODOW FROM d), TO_CHAR(d, 'FMDay'), EXTRACT(ISODOW FROM d) >= 6,
       d >= DATE '2017-01-01' AND d < DATE '2018-09-01'
FROM GENERATE_SERIES(TIMESTAMP '2016-01-01', TIMESTAMP '2018-12-31', INTERVAL '1 day') AS d
ON CONFLICT (date_key) DO NOTHING;

-- ---------- the "unknown" rows ----------
INSERT INTO warehouse.dim_geography (geography_key, zip_prefix, city, state)
OVERRIDING SYSTEM VALUE VALUES (-1, 'unknown', 'unknown', 'unknown') ON CONFLICT DO NOTHING;
INSERT INTO warehouse.dim_customers
    (customer_key, customer_unique_id, zip_prefix, city, state, valid_from, valid_to, is_current)
OVERRIDING SYSTEM VALUE
VALUES (-1, 'unknown', 'unknown', 'unknown', 'unknown', '1900-01-01', '9999-12-31', TRUE) ON CONFLICT DO NOTHING;
INSERT INTO warehouse.dim_products (product_key, product_id, category)
OVERRIDING SYSTEM VALUE VALUES (-1, 'unknown', 'unknown') ON CONFLICT DO NOTHING;
INSERT INTO warehouse.dim_sellers (seller_key, seller_id, zip_prefix, city, state)
OVERRIDING SYSTEM VALUE VALUES (-1, 'unknown', 'unknown', 'unknown', 'unknown') ON CONFLICT DO NOTHING;

-- ---------- dim_geography ----------
-- Zip prefixes that customers use but the map file lacks are added without coordinates.
INSERT INTO warehouse.dim_geography AS t
    (zip_prefix, city, state, latitude, longitude)
SELECT zip_prefix, city, state, latitude, longitude FROM staging.zip_locations
UNION ALL
SELECT c.zip_prefix, MODE() WITHIN GROUP (ORDER BY c.city), MODE() WITHIN GROUP (ORDER BY c.state), NULL, NULL
FROM staging.customers c
WHERE NOT EXISTS (SELECT 1 FROM staging.zip_locations z WHERE z.zip_prefix = c.zip_prefix)
GROUP BY c.zip_prefix
ON CONFLICT (zip_prefix) DO UPDATE SET
    city      = EXCLUDED.city,
    state     = EXCLUDED.state,
    latitude  = EXCLUDED.latitude,
    longitude = EXCLUDED.longitude
WHERE (t.city, t.state, t.latitude, t.longitude)
   IS DISTINCT FROM (EXCLUDED.city, EXCLUDED.state, EXCLUDED.latitude, EXCLUDED.longitude);

-- ---------- dim_customers (SCD Type 2) ----------
-- Step 1. Work out the address history of every person in this batch.
--   LAG looks at the previous order's zip: a different zip starts a new version.
--   LEAD looks at the next version's start: that is where this version ends.
CREATE TEMP TABLE customer_versions ON COMMIT DROP AS
WITH addresses AS (
    SELECT DISTINCT ON (c.customer_unique_id, o.purchased_at)
           c.customer_unique_id, o.purchased_at, c.zip_prefix, c.city, c.state
    FROM staging.orders o
    JOIN staging.customers c ON c.customer_id = o.customer_id
    CROSS JOIN batch_window w
    WHERE o.purchased_at <= w.to_time
      AND c.customer_unique_id IN (SELECT customer_unique_id FROM batch_orders)
    ORDER BY c.customer_unique_id, o.purchased_at, o.order_id
), compared AS (
    SELECT *, LAG(zip_prefix) OVER (PARTITION BY customer_unique_id ORDER BY purchased_at) AS previous_zip
    FROM addresses
), changes AS (
    SELECT * FROM compared WHERE previous_zip IS DISTINCT FROM zip_prefix
)
SELECT customer_unique_id, zip_prefix, city, state,
       -- The first version has no known start, so it begins in 1900.
       CASE WHEN previous_zip IS NULL THEN TIMESTAMP '1900-01-01' ELSE purchased_at END AS valid_from,
       COALESCE(LEAD(purchased_at) OVER person, TIMESTAMP '9999-12-31') AS valid_to,
       LEAD(purchased_at) OVER person IS NULL AS is_current
FROM changes
WINDOW person AS (PARTITION BY customer_unique_id ORDER BY purchased_at);

-- Step 2. Close versions that have ended. The old address is kept.
UPDATE warehouse.dim_customers t
SET valid_to = v.valid_to, is_current = FALSE
FROM customer_versions v
WHERE t.customer_unique_id = v.customer_unique_id AND t.valid_from = v.valid_from
  AND t.is_current AND NOT v.is_current;

-- Step 3. Add the versions we do not have yet.
INSERT INTO warehouse.dim_customers
    (customer_unique_id, zip_prefix, city, state, valid_from, valid_to, is_current)
SELECT customer_unique_id, zip_prefix, city, state, valid_from, valid_to, is_current
FROM customer_versions
ON CONFLICT (customer_unique_id, valid_from) DO NOTHING;

-- ---------- dim_products ----------
INSERT INTO warehouse.dim_products AS t
    (product_id, category, photos, weight_g, length_cm, height_cm, width_cm)
SELECT product_id, category, photos, weight_g, length_cm, height_cm, width_cm
FROM staging.products
WHERE TRUE
ON CONFLICT (product_id) DO UPDATE SET
    category  = EXCLUDED.category,
    photos    = EXCLUDED.photos,
    weight_g  = EXCLUDED.weight_g,
    length_cm = EXCLUDED.length_cm,
    height_cm = EXCLUDED.height_cm,
    width_cm  = EXCLUDED.width_cm
WHERE (t.category, t.photos, t.weight_g, t.length_cm, t.height_cm, t.width_cm)
   IS DISTINCT FROM (EXCLUDED.category, EXCLUDED.photos, EXCLUDED.weight_g, EXCLUDED.length_cm, EXCLUDED.height_cm, EXCLUDED.width_cm);

-- ---------- dim_sellers ----------
INSERT INTO warehouse.dim_sellers AS t
    (seller_id, zip_prefix, city, state)
SELECT seller_id, zip_prefix, city, state
FROM staging.sellers
WHERE TRUE
ON CONFLICT (seller_id) DO UPDATE SET
    zip_prefix = EXCLUDED.zip_prefix,
    city       = EXCLUDED.city,
    state      = EXCLUDED.state
WHERE (t.zip_prefix, t.city, t.state)
   IS DISTINCT FROM (EXCLUDED.zip_prefix, EXCLUDED.city, EXCLUDED.state);

-- ---------- fact_orders ----------
-- Items and payments are each added up to one row per order BEFORE the join.
-- That is what prevents the fan-out we saw in the EDA notebook.
INSERT INTO warehouse.fact_orders AS t
    (order_id, customer_key, geography_key, purchase_date_key, delivered_date_key, estimated_date_key, status, purchased_at, item_count, item_value, freight_value, payment_value, delivery_days, is_late, has_date_issue)
WITH items AS (
    SELECT order_id, COUNT(*) AS item_count, SUM(price) AS item_value, SUM(freight) AS freight_value
    FROM staging.order_items WHERE order_id IN (SELECT order_id FROM batch_orders) GROUP BY order_id
), payments AS (
    SELECT order_id, SUM(payment_value) AS payment_value
    FROM staging.order_payments WHERE order_id IN (SELECT order_id FROM batch_orders) GROUP BY order_id
)
SELECT o.order_id,
       COALESCE(dc.customer_key, -1),
       COALESCE(dg.geography_key, -1),
       TO_CHAR(o.purchased_at, 'YYYYMMDD')::INTEGER,
       TO_CHAR(o.delivered_at, 'YYYYMMDD')::INTEGER,
       TO_CHAR(o.estimated_date, 'YYYYMMDD')::INTEGER,
       o.status,
       o.purchased_at,
       COALESCE(i.item_count, 0), COALESCE(i.item_value, 0), COALESCE(i.freight_value, 0),
       COALESCE(p.payment_value, 0),
       CASE WHEN o.status = 'delivered'
            THEN ROUND(EXTRACT(EPOCH FROM o.delivered_at - o.purchased_at) / 86400, 2) END,
       CASE WHEN o.status = 'delivered'
            THEN o.delivered_at::DATE > o.estimated_date END,
       o.has_date_issue
FROM batch_orders o
-- The version that was valid when the order was placed, not the latest one.
LEFT JOIN warehouse.dim_customers dc
       ON dc.customer_unique_id = o.customer_unique_id
      AND o.purchased_at >= dc.valid_from AND o.purchased_at < dc.valid_to
LEFT JOIN warehouse.dim_geography dg ON dg.zip_prefix = o.zip_prefix
LEFT JOIN items i    ON i.order_id = o.order_id
LEFT JOIN payments p ON p.order_id = o.order_id
WHERE TRUE
ON CONFLICT (order_id) DO UPDATE SET
    customer_key       = EXCLUDED.customer_key,
    geography_key      = EXCLUDED.geography_key,
    purchase_date_key  = EXCLUDED.purchase_date_key,
    delivered_date_key = EXCLUDED.delivered_date_key,
    estimated_date_key = EXCLUDED.estimated_date_key,
    status             = EXCLUDED.status,
    purchased_at       = EXCLUDED.purchased_at,
    item_count         = EXCLUDED.item_count,
    item_value         = EXCLUDED.item_value,
    freight_value      = EXCLUDED.freight_value,
    payment_value      = EXCLUDED.payment_value,
    delivery_days      = EXCLUDED.delivery_days,
    is_late            = EXCLUDED.is_late,
    has_date_issue     = EXCLUDED.has_date_issue
WHERE (t.customer_key, t.geography_key, t.purchase_date_key, t.delivered_date_key, t.estimated_date_key, t.status, t.purchased_at, t.item_count, t.item_value, t.freight_value, t.payment_value, t.delivery_days, t.is_late, t.has_date_issue)
   IS DISTINCT FROM (EXCLUDED.customer_key, EXCLUDED.geography_key, EXCLUDED.purchase_date_key, EXCLUDED.delivered_date_key, EXCLUDED.estimated_date_key, EXCLUDED.status, EXCLUDED.purchased_at, EXCLUDED.item_count, EXCLUDED.item_value, EXCLUDED.freight_value, EXCLUDED.payment_value, EXCLUDED.delivery_days, EXCLUDED.is_late, EXCLUDED.has_date_issue);

-- ---------- fact_order_items ----------
INSERT INTO warehouse.fact_order_items AS t
    (order_id, order_item_id, product_key, seller_key, customer_key, geography_key, purchase_date_key, price, freight_value)
SELECT i.order_id, i.order_item_id,
       COALESCE(dp.product_key, -1), COALESCE(ds.seller_key, -1),
       f.customer_key, f.geography_key, f.purchase_date_key, i.price, i.freight
FROM staging.order_items i
JOIN batch_orders b ON b.order_id = i.order_id
JOIN warehouse.fact_orders f       ON f.order_id = i.order_id
LEFT JOIN warehouse.dim_products dp ON dp.product_id = i.product_id
LEFT JOIN warehouse.dim_sellers ds  ON ds.seller_id = i.seller_id
WHERE TRUE
ON CONFLICT (order_id, order_item_id) DO UPDATE SET
    product_key       = EXCLUDED.product_key,
    seller_key        = EXCLUDED.seller_key,
    customer_key      = EXCLUDED.customer_key,
    geography_key     = EXCLUDED.geography_key,
    purchase_date_key = EXCLUDED.purchase_date_key,
    price             = EXCLUDED.price,
    freight_value     = EXCLUDED.freight_value
WHERE (t.product_key, t.seller_key, t.customer_key, t.geography_key, t.purchase_date_key, t.price, t.freight_value)
   IS DISTINCT FROM (EXCLUDED.product_key, EXCLUDED.seller_key, EXCLUDED.customer_key, EXCLUDED.geography_key, EXCLUDED.purchase_date_key, EXCLUDED.price, EXCLUDED.freight_value);

-- ---------- fact_payments ----------
INSERT INTO warehouse.fact_payments AS t
    (order_id, payment_sequential, customer_key, geography_key, purchase_date_key, payment_type, installments, payment_value)
SELECT p.order_id, p.payment_sequential, f.customer_key, f.geography_key, f.purchase_date_key,
       p.payment_type, p.installments, p.payment_value
FROM staging.order_payments p
JOIN batch_orders b ON b.order_id = p.order_id
JOIN warehouse.fact_orders f ON f.order_id = p.order_id
WHERE TRUE
ON CONFLICT (order_id, payment_sequential) DO UPDATE SET
    customer_key      = EXCLUDED.customer_key,
    geography_key     = EXCLUDED.geography_key,
    purchase_date_key = EXCLUDED.purchase_date_key,
    payment_type      = EXCLUDED.payment_type,
    installments      = EXCLUDED.installments,
    payment_value     = EXCLUDED.payment_value
WHERE (t.customer_key, t.geography_key, t.purchase_date_key, t.payment_type, t.installments, t.payment_value)
   IS DISTINCT FROM (EXCLUDED.customer_key, EXCLUDED.geography_key, EXCLUDED.purchase_date_key, EXCLUDED.payment_type, EXCLUDED.installments, EXCLUDED.payment_value);

-- ---------- fact_reviews ----------
INSERT INTO warehouse.fact_reviews AS t
    (review_id, order_id, customer_key, geography_key, created_date_key, score, has_comment)
SELECT r.review_id, r.order_id, f.customer_key, f.geography_key,
       TO_CHAR(r.created_date, 'YYYYMMDD')::INTEGER, r.score, r.comment_message IS NOT NULL
FROM staging.order_reviews r
JOIN batch_orders b ON b.order_id = r.order_id
CROSS JOIN batch_window w
JOIN warehouse.fact_orders f ON f.order_id = r.order_id
WHERE r.answered_at <= w.to_time
ON CONFLICT (review_id, order_id) DO UPDATE SET
    customer_key     = EXCLUDED.customer_key,
    geography_key    = EXCLUDED.geography_key,
    created_date_key = EXCLUDED.created_date_key,
    score            = EXCLUDED.score,
    has_comment      = EXCLUDED.has_comment
WHERE (t.customer_key, t.geography_key, t.created_date_key, t.score, t.has_comment)
   IS DISTINCT FROM (EXCLUDED.customer_key, EXCLUDED.geography_key, EXCLUDED.created_date_key, EXCLUDED.score, EXCLUDED.has_comment);

-- Refresh the statistics PostgreSQL uses to plan the checks that come next.
ANALYZE warehouse.dim_customers, warehouse.dim_products, warehouse.dim_sellers, warehouse.dim_geography,
        warehouse.fact_orders, warehouse.fact_order_items, warehouse.fact_payments, warehouse.fact_reviews;
