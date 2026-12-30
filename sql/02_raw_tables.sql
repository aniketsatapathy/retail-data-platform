-- Raw tables copy the CSV files exactly. Every source column is TEXT, so a
-- strange value can never stop a load. Types are applied in staging.
-- Source spelling mistakes (product_name_lenght) are kept on purpose.
-- _source_row is the record's position in the file, for tracing problems back.

CREATE TABLE IF NOT EXISTS raw.customers (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    customer_id TEXT,
    customer_unique_id TEXT,
    customer_zip_code_prefix TEXT,
    customer_city TEXT,
    customer_state TEXT
);

CREATE TABLE IF NOT EXISTS raw.geolocation (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    geolocation_zip_code_prefix TEXT,
    geolocation_lat TEXT,
    geolocation_lng TEXT,
    geolocation_city TEXT,
    geolocation_state TEXT
);

CREATE TABLE IF NOT EXISTS raw.order_items (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    order_id TEXT,
    order_item_id TEXT,
    product_id TEXT,
    seller_id TEXT,
    shipping_limit_date TEXT,
    price TEXT,
    freight_value TEXT
);

CREATE TABLE IF NOT EXISTS raw.order_payments (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    order_id TEXT,
    payment_sequential TEXT,
    payment_type TEXT,
    payment_installments TEXT,
    payment_value TEXT
);

CREATE TABLE IF NOT EXISTS raw.order_reviews (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    review_id TEXT,
    order_id TEXT,
    review_score TEXT,
    review_comment_title TEXT,
    review_comment_message TEXT,
    review_creation_date TEXT,
    review_answer_timestamp TEXT
);

CREATE TABLE IF NOT EXISTS raw.orders (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    order_id TEXT,
    customer_id TEXT,
    order_status TEXT,
    order_purchase_timestamp TEXT,
    order_approved_at TEXT,
    order_delivered_carrier_date TEXT,
    order_delivered_customer_date TEXT,
    order_estimated_delivery_date TEXT
);

CREATE TABLE IF NOT EXISTS raw.products (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    product_id TEXT,
    product_category_name TEXT,
    product_name_lenght TEXT,
    product_description_lenght TEXT,
    product_photos_qty TEXT,
    product_weight_g TEXT,
    product_length_cm TEXT,
    product_height_cm TEXT,
    product_width_cm TEXT
);

CREATE TABLE IF NOT EXISTS raw.sellers (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    seller_id TEXT,
    seller_zip_code_prefix TEXT,
    seller_city TEXT,
    seller_state TEXT
);

CREATE TABLE IF NOT EXISTS raw.product_category_name_translation (
    _source_row BIGINT GENERATED ALWAYS AS IDENTITY,
    product_category_name TEXT,
    product_category_name_english TEXT
);
