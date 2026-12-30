-- Raw to staging. Rebuilt from scratch on every run, inside one transaction.
--
-- Each table follows the same three steps:
--   1. Check:  give every raw row a reject_reason, or NULL if it is fine.
--   2. Reject: write the bad rows to staging.record_issues.
--   3. Load:   convert the good rows to real types.
--
-- PG_INPUT_IS_VALID (PostgreSQL 16+) asks "would this text convert?" without failing.
-- CASE stops at the first match, so later lines can safely convert the value.

TRUNCATE staging.record_issues, staging.category_translation, staging.customers,
         staging.sellers, staging.products, staging.orders, staging.order_items,
         staging.order_payments, staging.order_reviews, staging.zip_locations;

-- ---------- customers ----------
CREATE TEMP TABLE checked_customers ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN customer_id IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN customer_unique_id IS NULL THEN 'missing person ID'
        WHEN COALESCE(customer_zip_code_prefix, '') !~ '^[0-9]{5}$' THEN 'invalid zip prefix'
        WHEN staging.clean_city(customer_city) IS NULL OR customer_state IS NULL THEN 'missing city or state'
    END AS reject_reason
FROM raw.customers;

INSERT INTO staging.record_issues
SELECT 'raw.customers', _source_row, customer_id, 'REJECT', reject_reason
FROM checked_customers WHERE reject_reason IS NOT NULL;

INSERT INTO staging.customers
SELECT customer_id, customer_unique_id, customer_zip_code_prefix,
       staging.clean_city(customer_city), UPPER(TRIM(customer_state))
FROM checked_customers WHERE reject_reason IS NULL;

-- ---------- sellers ----------
CREATE TEMP TABLE checked_sellers ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN seller_id IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY seller_id ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN COALESCE(seller_zip_code_prefix, '') !~ '^[0-9]{5}$' THEN 'invalid zip prefix'
        WHEN seller_state IS NULL THEN 'missing state'
    END AS reject_reason
FROM raw.sellers;

INSERT INTO staging.record_issues
SELECT 'raw.sellers', _source_row, seller_id, 'REJECT', reject_reason
FROM checked_sellers WHERE reject_reason IS NOT NULL;

-- Sellers typed their own city: "santo andre/sao paulo", an email, a number.
-- Keep the part before / \ , or ( and use 'unknown' if it has digits or an @.
INSERT INTO staging.sellers
SELECT seller_id, seller_zip_code_prefix,
       CASE WHEN seller_city ~ '[0-9@]' THEN 'unknown'
            ELSE COALESCE(staging.clean_city(REGEXP_REPLACE(seller_city, '[/\\,(].*$', '')), 'unknown') END,
       UPPER(TRIM(seller_state))
FROM checked_sellers WHERE reject_reason IS NULL;

-- ---------- category translation ----------
INSERT INTO staging.category_translation
SELECT product_category_name, product_category_name_english, FALSE
FROM raw.product_category_name_translation;

-- Two categories have no translation in the source, so we add our own.
INSERT INTO staging.category_translation VALUES
    ('pc_gamer', 'pc_gamer', TRUE),
    ('portateis_cozinha_e_preparadores_de_alimentos', 'portable_kitchen_food_preparers', TRUE)
ON CONFLICT (category_pt) DO NOTHING;

-- ---------- products ----------
CREATE TEMP TABLE checked_products ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN product_id IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN NOT PG_INPUT_IS_VALID(product_photos_qty, 'integer') OR NOT PG_INPUT_IS_VALID(product_weight_g, 'integer') OR NOT PG_INPUT_IS_VALID(product_length_cm, 'integer') OR NOT PG_INPUT_IS_VALID(product_height_cm, 'integer') OR NOT PG_INPUT_IS_VALID(product_width_cm, 'integer') THEN 'invalid number'
    END AS reject_reason
FROM raw.products;

INSERT INTO staging.record_issues
SELECT 'raw.products', _source_row, product_id, 'REJECT', reject_reason
FROM checked_products WHERE reject_reason IS NOT NULL;

-- A weight of 0 is impossible, so NULLIF turns it into "missing".
INSERT INTO staging.products
SELECT p.product_id, COALESCE(t.category, p.product_category_name, 'unknown'), p.product_category_name,
       p.product_photos_qty::INTEGER, NULLIF(p.product_weight_g::INTEGER, 0),
       p.product_length_cm::INTEGER, p.product_height_cm::INTEGER, p.product_width_cm::INTEGER
FROM checked_products p
LEFT JOIN staging.category_translation t ON t.category_pt = p.product_category_name
WHERE p.reject_reason IS NULL;

-- ---------- orders ----------
CREATE TEMP TABLE checked_orders ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN order_id IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN customer_id IS NULL OR order_status IS NULL THEN 'missing customer or status'
        WHEN order_purchase_timestamp IS NULL OR order_estimated_delivery_date IS NULL THEN 'missing required date'
        WHEN NOT PG_INPUT_IS_VALID(order_purchase_timestamp, 'timestamp')
             OR NOT PG_INPUT_IS_VALID(order_approved_at, 'timestamp')
             OR NOT PG_INPUT_IS_VALID(order_delivered_carrier_date, 'timestamp')
             OR NOT PG_INPUT_IS_VALID(order_delivered_customer_date, 'timestamp')
             OR NOT PG_INPUT_IS_VALID(order_estimated_delivery_date, 'timestamp') THEN 'invalid date'
    END AS reject_reason
FROM raw.orders;

INSERT INTO staging.record_issues
SELECT 'raw.orders', _source_row, order_id, 'REJECT', reject_reason
FROM checked_orders WHERE reject_reason IS NOT NULL;

INSERT INTO staging.orders
SELECT order_id, customer_id, LOWER(TRIM(order_status)),
       order_purchase_timestamp::TIMESTAMP, order_approved_at::TIMESTAMP,
       order_delivered_carrier_date::TIMESTAMP, order_delivered_customer_date::TIMESTAMP,
       order_estimated_delivery_date::TIMESTAMP::DATE
FROM checked_orders WHERE reject_reason IS NULL;

-- ---------- order_items ----------
CREATE TEMP TABLE checked_order_items ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN order_id IS NULL OR order_item_id IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY order_id, order_item_id ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN product_id IS NULL OR seller_id IS NULL OR price IS NULL OR freight_value IS NULL
             OR shipping_limit_date IS NULL THEN 'missing required value'
        WHEN NOT PG_INPUT_IS_VALID(order_item_id, 'integer')
             OR NOT PG_INPUT_IS_VALID(price, 'numeric')
             OR NOT PG_INPUT_IS_VALID(freight_value, 'numeric')
             OR NOT PG_INPUT_IS_VALID(shipping_limit_date, 'timestamp') THEN 'invalid number or date'
        WHEN price::NUMERIC <= 0 OR freight_value::NUMERIC < 0 THEN 'price or freight out of range'
        WHEN NOT EXISTS (SELECT 1 FROM staging.orders o WHERE o.order_id = order_items.order_id)
             THEN 'its order was not loaded'
    END AS reject_reason
FROM raw.order_items;

INSERT INTO staging.record_issues
SELECT 'raw.order_items', _source_row, order_id || ' / ' || order_item_id, 'REJECT', reject_reason
FROM checked_order_items WHERE reject_reason IS NOT NULL;

INSERT INTO staging.order_items
SELECT order_id, order_item_id::INTEGER, product_id, seller_id,
       shipping_limit_date::TIMESTAMP, price::NUMERIC, freight_value::NUMERIC
FROM checked_order_items WHERE reject_reason IS NULL;

-- ---------- order_payments ----------
CREATE TEMP TABLE checked_order_payments ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN order_id IS NULL OR payment_sequential IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY order_id, payment_sequential ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN payment_type IS NULL OR payment_installments IS NULL OR payment_value IS NULL THEN 'missing required value'
        WHEN NOT PG_INPUT_IS_VALID(payment_sequential, 'integer')
             OR NOT PG_INPUT_IS_VALID(payment_installments, 'integer')
             OR NOT PG_INPUT_IS_VALID(payment_value, 'numeric') THEN 'invalid number'
        WHEN payment_value::NUMERIC < 0 THEN 'negative payment'
        WHEN NOT EXISTS (SELECT 1 FROM staging.orders o WHERE o.order_id = order_payments.order_id)
             THEN 'its order was not loaded'
    END AS reject_reason
FROM raw.order_payments;

INSERT INTO staging.record_issues
SELECT 'raw.order_payments', _source_row, order_id || ' / ' || payment_sequential, 'REJECT', reject_reason
FROM checked_order_payments WHERE reject_reason IS NOT NULL;

INSERT INTO staging.order_payments
SELECT order_id, payment_sequential::INTEGER, LOWER(TRIM(payment_type)),
       payment_installments::INTEGER, payment_value::NUMERIC
FROM checked_order_payments WHERE reject_reason IS NULL;

-- ---------- order_reviews ----------
CREATE TEMP TABLE checked_order_reviews ON COMMIT DROP AS
SELECT *,
    CASE
        WHEN review_id IS NULL OR order_id IS NULL THEN 'missing key'
        WHEN ROW_NUMBER() OVER (PARTITION BY review_id, order_id ORDER BY _source_row) > 1 THEN 'repeated key'
        WHEN COALESCE(review_score, '') !~ '^[1-5]$' THEN 'score is not 1 to 5'
        WHEN review_creation_date IS NULL OR review_answer_timestamp IS NULL THEN 'missing required date'
        WHEN NOT PG_INPUT_IS_VALID(review_creation_date, 'timestamp') OR NOT PG_INPUT_IS_VALID(review_answer_timestamp, 'timestamp') THEN 'invalid date'
        WHEN NOT EXISTS (SELECT 1 FROM staging.orders o WHERE o.order_id = order_reviews.order_id)
             THEN 'its order was not loaded'
    END AS reject_reason
FROM raw.order_reviews;

INSERT INTO staging.record_issues
SELECT 'raw.order_reviews', _source_row, review_id || ' / ' || order_id, 'REJECT', reject_reason
FROM checked_order_reviews WHERE reject_reason IS NOT NULL;

INSERT INTO staging.order_reviews
SELECT review_id, order_id, review_score::INTEGER,
       NULLIF(TRIM(review_comment_title), ''), NULLIF(TRIM(review_comment_message), ''),
       review_creation_date::TIMESTAMP::DATE, review_answer_timestamp::TIMESTAMP
FROM checked_order_reviews WHERE reject_reason IS NULL;

-- ---------- geolocation ----------
-- No key here: repeats are expected, and are combined below, not rejected.
--
-- A million rows hold only about 8,000 different city spellings. Cleaning each
-- spelling once, and joining the result, is much faster than cleaning every row.
CREATE TEMP TABLE clean_cities ON COMMIT DROP AS
SELECT geolocation_city, staging.clean_city(geolocation_city) AS city
FROM (SELECT DISTINCT geolocation_city FROM raw.geolocation) AS spellings;

CREATE TEMP TABLE checked_geolocation ON COMMIT DROP AS
SELECT g.*, c.city,
    CASE
        WHEN COALESCE(geolocation_zip_code_prefix, '') !~ '^[0-9]{5}$' THEN 'invalid zip prefix'
        WHEN geolocation_state IS NULL OR c.city IS NULL THEN 'missing city or state'
        WHEN geolocation_lat IS NULL OR geolocation_lng IS NULL
             OR NOT PG_INPUT_IS_VALID(geolocation_lat, 'numeric')
             OR NOT PG_INPUT_IS_VALID(geolocation_lng, 'numeric') THEN 'invalid coordinates'
        WHEN geolocation_lat::NUMERIC NOT BETWEEN -34 AND 5.5
             OR geolocation_lng::NUMERIC NOT BETWEEN -74 AND -34 THEN 'point is outside Brazil'
    END AS reject_reason
FROM raw.geolocation g
LEFT JOIN clean_cities c ON c.geolocation_city = g.geolocation_city;

INSERT INTO staging.record_issues
SELECT 'raw.geolocation', _source_row, geolocation_zip_code_prefix, 'REJECT', reject_reason
FROM checked_geolocation WHERE reject_reason IS NOT NULL;

-- Median position: one wrong point barely moves it, unlike an average.
-- MODE() picks the most common spelling of the city.
INSERT INTO staging.zip_locations
SELECT geolocation_zip_code_prefix,
       MODE() WITHIN GROUP (ORDER BY city),
       MODE() WITHIN GROUP (ORDER BY geolocation_state),
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY geolocation_lat::DOUBLE PRECISION),
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY geolocation_lng::DOUBLE PRECISION),
       COUNT(*)
FROM checked_geolocation
WHERE reject_reason IS NULL
GROUP BY geolocation_zip_code_prefix;

-- ---------- rows to review: loaded, but suspicious ----------
INSERT INTO staging.record_issues
SELECT 'raw.orders', r._source_row, r.order_id, 'REVIEW', issue.reason
FROM staging.orders o
JOIN checked_orders r ON r.order_id = o.order_id AND r.reject_reason IS NULL
CROSS JOIN LATERAL (VALUES
    ('sent to carrier before purchase',     o.sent_to_carrier_at < o.purchased_at),
    ('sent to carrier before approval',     o.sent_to_carrier_at < o.approved_at),
    ('delivered before the carrier had it', o.delivered_at < o.sent_to_carrier_at),
    ('delivered, but no delivery date',     o.status = 'delivered' AND o.delivered_at IS NULL),
    ('delivery date, but another status',   o.status <> 'delivered' AND o.delivered_at IS NOT NULL),
    ('no payment recorded', NOT EXISTS (SELECT 1 FROM staging.order_payments p WHERE p.order_id = o.order_id))
) AS issue (reason, is_true)
WHERE issue.is_true;

INSERT INTO staging.record_issues
SELECT 'raw.order_payments', _source_row, order_id || ' / ' || payment_sequential, 'REVIEW',
       CASE WHEN payment_value::NUMERIC = 0 THEN 'payment of zero' ELSE 'zero installments' END
FROM checked_order_payments
WHERE reject_reason IS NULL AND (payment_value::NUMERIC = 0 OR payment_installments::INTEGER = 0);

INSERT INTO staging.record_issues
SELECT 'raw.products', _source_row, product_id, 'REVIEW', 'weight of zero, treated as missing'
FROM checked_products
WHERE reject_reason IS NULL AND product_weight_g::INTEGER = 0;

INSERT INTO staging.record_issues
SELECT 'raw.sellers', r._source_row, r.seller_id, 'REVIEW', 'state does not match the zip prefix'
FROM staging.sellers s
JOIN checked_sellers r ON r.seller_id = s.seller_id AND r.reject_reason IS NULL
JOIN staging.zip_locations z ON z.zip_prefix = s.zip_prefix
WHERE z.state <> s.state;

INSERT INTO staging.record_issues
SELECT 'raw.sellers', r._source_row, r.seller_id, 'REVIEW', 'city could not be read'
FROM staging.sellers s
JOIN checked_sellers r ON r.seller_id = s.seller_id AND r.reject_reason IS NULL
WHERE s.city = 'unknown';

-- Refresh the statistics PostgreSQL uses to plan the queries that come next.
ANALYZE staging.customers, staging.sellers, staging.products, staging.orders, staging.order_items,
        staging.order_payments, staging.order_reviews, staging.zip_locations, staging.record_issues;
