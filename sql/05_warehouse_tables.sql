-- Warehouse: a star schema. Facts hold measurements, dimensions describe them.
-- Surrogate keys (..._key) are our own numbers. Source IDs are kept beside them.
-- Key -1 means "unknown", so a fact never loses its row because a lookup failed.

CREATE TABLE IF NOT EXISTS warehouse.dim_date (
    date_key            INTEGER PRIMARY KEY,   -- 20171124
    full_date           DATE     NOT NULL UNIQUE,
    year                SMALLINT NOT NULL,
    quarter             SMALLINT NOT NULL,
    month               SMALLINT NOT NULL,
    month_name          TEXT     NOT NULL,
    month_start         DATE     NOT NULL,
    day_of_week         SMALLINT NOT NULL,     -- 1 = Monday
    day_name            TEXT     NOT NULL,
    is_weekend          BOOLEAN  NOT NULL,
    is_complete_month   BOOLEAN  NOT NULL      -- Jan 2017 to Aug 2018: safe for trends
);

CREATE TABLE IF NOT EXISTS warehouse.dim_geography (
    geography_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zip_prefix    TEXT NOT NULL UNIQUE,
    city          TEXT NOT NULL,
    state         TEXT NOT NULL,
    latitude      NUMERIC(9,6),
    longitude     NUMERIC(9,6)
);

-- SCD Type 2: one row per VERSION of a person. A new address adds a row,
-- and the old row stays with an end date.
CREATE TABLE IF NOT EXISTS warehouse.dim_customers (
    customer_key       INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_unique_id TEXT NOT NULL,          -- business key: the person, not the order
    zip_prefix         TEXT NOT NULL,
    city               TEXT NOT NULL,
    state              TEXT NOT NULL,
    valid_from         TIMESTAMP NOT NULL,     -- included
    valid_to           TIMESTAMP NOT NULL,     -- not included. 9999-12-31 = still valid
    is_current         BOOLEAN   NOT NULL,
    UNIQUE (customer_unique_id, valid_from),
    CHECK (valid_from < valid_to)
);
-- The database itself refuses a second current version for the same person.
CREATE UNIQUE INDEX IF NOT EXISTS ux_customers_one_current
    ON warehouse.dim_customers (customer_unique_id) WHERE is_current;

CREATE TABLE IF NOT EXISTS warehouse.dim_products (
    product_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id  TEXT NOT NULL UNIQUE,
    category    TEXT NOT NULL,
    photos      INTEGER,
    weight_g    INTEGER,
    length_cm   INTEGER,
    height_cm   INTEGER,
    width_cm    INTEGER
);

CREATE TABLE IF NOT EXISTS warehouse.dim_sellers (
    seller_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seller_id  TEXT NOT NULL UNIQUE,
    zip_prefix TEXT NOT NULL,
    city       TEXT NOT NULL,
    state      TEXT NOT NULL
);

-- Grain: one row per order.
CREATE TABLE IF NOT EXISTS warehouse.fact_orders (
    order_id            TEXT PRIMARY KEY,
    customer_key        INTEGER NOT NULL REFERENCES warehouse.dim_customers,
    geography_key       INTEGER NOT NULL REFERENCES warehouse.dim_geography,  -- where this order was sent
    purchase_date_key   INTEGER NOT NULL REFERENCES warehouse.dim_date,
    delivered_date_key  INTEGER          REFERENCES warehouse.dim_date,       -- empty if not delivered
    estimated_date_key  INTEGER NOT NULL REFERENCES warehouse.dim_date,
    status              TEXT      NOT NULL,
    purchased_at        TIMESTAMP NOT NULL,
    item_count          INTEGER       NOT NULL,
    item_value          NUMERIC(12,2) NOT NULL,
    freight_value       NUMERIC(12,2) NOT NULL,
    gmv                 NUMERIC(12,2) GENERATED ALWAYS AS (item_value + freight_value) STORED,
    payment_value       NUMERIC(12,2) NOT NULL,
    delivery_days       NUMERIC(8,2),   -- delivered orders only
    is_late             BOOLEAN,        -- delivered orders only, by calendar day
    has_date_issue      BOOLEAN NOT NULL
);

-- Grain: one row per item line in an order.
CREATE TABLE IF NOT EXISTS warehouse.fact_order_items (
    order_id          TEXT    NOT NULL,
    order_item_id     INTEGER NOT NULL,
    product_key       INTEGER NOT NULL REFERENCES warehouse.dim_products,
    seller_key        INTEGER NOT NULL REFERENCES warehouse.dim_sellers,
    customer_key      INTEGER NOT NULL REFERENCES warehouse.dim_customers,
    geography_key     INTEGER NOT NULL REFERENCES warehouse.dim_geography,
    purchase_date_key INTEGER NOT NULL REFERENCES warehouse.dim_date,
    price             NUMERIC(12,2) NOT NULL,
    freight_value     NUMERIC(12,2) NOT NULL,
    gmv               NUMERIC(12,2) GENERATED ALWAYS AS (price + freight_value) STORED,
    PRIMARY KEY (order_id, order_item_id)
);

-- Grain: one row per payment towards an order.
CREATE TABLE IF NOT EXISTS warehouse.fact_payments (
    order_id           TEXT    NOT NULL,
    payment_sequential INTEGER NOT NULL,
    customer_key       INTEGER NOT NULL REFERENCES warehouse.dim_customers,
    geography_key      INTEGER NOT NULL REFERENCES warehouse.dim_geography,
    purchase_date_key  INTEGER NOT NULL REFERENCES warehouse.dim_date,  -- the source has no payment date
    payment_type       TEXT    NOT NULL,
    installments       INTEGER NOT NULL,
    payment_value      NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

-- Grain: one row per review of an order.
CREATE TABLE IF NOT EXISTS warehouse.fact_reviews (
    review_id         TEXT    NOT NULL,
    order_id          TEXT    NOT NULL,
    customer_key      INTEGER NOT NULL REFERENCES warehouse.dim_customers,
    geography_key     INTEGER NOT NULL REFERENCES warehouse.dim_geography,
    created_date_key  INTEGER NOT NULL REFERENCES warehouse.dim_date,
    score             SMALLINT NOT NULL CHECK (score BETWEEN 1 AND 5),
    has_comment       BOOLEAN  NOT NULL,
    PRIMARY KEY (review_id, order_id)
);

-- PostgreSQL indexes primary keys by itself, but not foreign keys.
CREATE INDEX IF NOT EXISTS ix_orders_date     ON warehouse.fact_orders (purchase_date_key);
CREATE INDEX IF NOT EXISTS ix_orders_customer ON warehouse.fact_orders (customer_key);
CREATE INDEX IF NOT EXISTS ix_items_date      ON warehouse.fact_order_items (purchase_date_key);
CREATE INDEX IF NOT EXISTS ix_items_product   ON warehouse.fact_order_items (product_key);
CREATE INDEX IF NOT EXISTS ix_items_seller    ON warehouse.fact_order_items (seller_key);
