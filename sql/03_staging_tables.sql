-- Staging: the same data as raw, with real types, clean text and enforced rules.

-- Lower case, no accents, single spaces: "São  Paulo" becomes "sao paulo".
-- NORMALIZE matters: "ã" can be stored as one character, or as "a" plus a separate
-- accent. They look identical, but do not match until they are normalized.
CREATE OR REPLACE FUNCTION staging.clean_city(city TEXT) RETURNS TEXT
LANGUAGE sql IMMUTABLE AS $$
    SELECT NULLIF(TRIM(REGEXP_REPLACE(
        TRANSLATE(LOWER(NORMALIZE(city, NFC)),
                  'áàâãäéèêëíìîïóòôõöúùûüçñÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑ´',
                  'aaaaaeeeeiiiiooooouuuucnaaaaaeeeeiiiiooooouuuucn'''),
        '\s+', ' ', 'g')), '')
$$;

-- Every problem row, with the reason.
-- REJECT = kept out of staging. REVIEW = kept in staging, but needs a look.
CREATE TABLE IF NOT EXISTS staging.record_issues (
    source_table TEXT   NOT NULL,
    source_row   BIGINT NOT NULL,          -- raw._source_row, the way back to the original
    record_key   TEXT,
    severity     TEXT   NOT NULL CHECK (severity IN ('REJECT', 'REVIEW')),
    reason       TEXT   NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.category_translation (
    category_pt    TEXT PRIMARY KEY,
    category       TEXT NOT NULL,
    added_by_us    BOOLEAN NOT NULL        -- true = not in the source file
);

CREATE TABLE IF NOT EXISTS staging.customers (
    customer_id        TEXT PRIMARY KEY,   -- one per order
    customer_unique_id TEXT NOT NULL,      -- the real person
    zip_prefix         TEXT NOT NULL,
    city               TEXT NOT NULL,
    state              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.sellers (
    seller_id  TEXT PRIMARY KEY,
    zip_prefix TEXT NOT NULL,
    city       TEXT NOT NULL,
    state      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.products (
    product_id  TEXT PRIMARY KEY,
    category    TEXT NOT NULL,             -- English, or 'unknown'
    category_pt TEXT,
    photos      INTEGER,
    weight_g    INTEGER,
    length_cm   INTEGER,
    height_cm   INTEGER,
    width_cm    INTEGER
);

CREATE TABLE IF NOT EXISTS staging.orders (
    order_id          TEXT PRIMARY KEY,
    customer_id       TEXT      NOT NULL,
    status            TEXT      NOT NULL,
    purchased_at      TIMESTAMP NOT NULL,
    approved_at       TIMESTAMP,
    sent_to_carrier_at TIMESTAMP,
    delivered_at      TIMESTAMP,
    estimated_date    DATE      NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.order_items (
    order_id          TEXT          NOT NULL,
    order_item_id     INTEGER       NOT NULL,
    product_id        TEXT          NOT NULL,
    seller_id         TEXT          NOT NULL,
    shipping_limit_at TIMESTAMP     NOT NULL,
    price             NUMERIC(12,2) NOT NULL,
    freight           NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE IF NOT EXISTS staging.order_payments (
    order_id           TEXT          NOT NULL,
    payment_sequential INTEGER       NOT NULL,
    payment_type       TEXT          NOT NULL,
    installments       INTEGER       NOT NULL,
    payment_value      NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE IF NOT EXISTS staging.order_reviews (
    review_id       TEXT      NOT NULL,
    order_id        TEXT      NOT NULL,
    score           INTEGER   NOT NULL,
    comment_title   TEXT,
    comment_message TEXT,
    created_date    DATE      NOT NULL,
    answered_at     TIMESTAMP NOT NULL,
    PRIMARY KEY (review_id, order_id)
);

-- One row per zip prefix, reduced from about a million map points.
CREATE TABLE IF NOT EXISTS staging.zip_locations (
    zip_prefix TEXT PRIMARY KEY,
    city       TEXT NOT NULL,
    state      TEXT NOT NULL,
    latitude   NUMERIC(9,6) NOT NULL,
    longitude  NUMERIC(9,6) NOT NULL,
    map_points INTEGER NOT NULL            -- how many source rows were combined
);

-- Every comparison of totals between two layers.
CREATE TABLE IF NOT EXISTS audit.reconciliation (
    reconciliation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    execution_id      UUID          NOT NULL,
    checked_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    layer             TEXT          NOT NULL,
    check_name        TEXT          NOT NULL,
    expected          NUMERIC(18,2) NOT NULL,
    actual            NUMERIC(18,2) NOT NULL,
    status            TEXT          NOT NULL CHECK (status IN ('PASS', 'FAIL'))
);
