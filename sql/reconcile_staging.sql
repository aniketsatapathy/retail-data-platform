-- Each line compares two numbers that must be equal: raw = staged + rejected.
SELECT 'customers rows' AS check_name,
       (SELECT COUNT(*) FROM raw.customers) AS expected,
       (SELECT COUNT(*) FROM staging.customers)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.customers' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'sellers rows' AS check_name,
       (SELECT COUNT(*) FROM raw.sellers) AS expected,
       (SELECT COUNT(*) FROM staging.sellers)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.sellers' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'products rows' AS check_name,
       (SELECT COUNT(*) FROM raw.products) AS expected,
       (SELECT COUNT(*) FROM staging.products)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.products' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'orders rows' AS check_name,
       (SELECT COUNT(*) FROM raw.orders) AS expected,
       (SELECT COUNT(*) FROM staging.orders)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.orders' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'order_items rows' AS check_name,
       (SELECT COUNT(*) FROM raw.order_items) AS expected,
       (SELECT COUNT(*) FROM staging.order_items)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.order_items' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'order_payments rows' AS check_name,
       (SELECT COUNT(*) FROM raw.order_payments) AS expected,
       (SELECT COUNT(*) FROM staging.order_payments)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.order_payments' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'order_reviews rows' AS check_name,
       (SELECT COUNT(*) FROM raw.order_reviews) AS expected,
       (SELECT COUNT(*) FROM staging.order_reviews)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.order_reviews' AND severity = 'REJECT') AS actual
UNION ALL
SELECT 'geolocation points',
       (SELECT COUNT(*) FROM raw.geolocation),
       (SELECT SUM(map_points) FROM staging.zip_locations)
     + (SELECT COUNT(*) FROM staging.record_issues WHERE source_table = 'raw.geolocation' AND severity = 'REJECT')
UNION ALL
SELECT 'item price total (accepted rows)',
       (SELECT COALESCE(SUM(CASE WHEN PG_INPUT_IS_VALID(r.price, 'numeric') THEN r.price::NUMERIC END), 0)
        FROM raw.order_items r
        WHERE NOT EXISTS (SELECT 1 FROM staging.record_issues i
                          WHERE i.source_table = 'raw.order_items' AND i.severity = 'REJECT' AND i.source_row = r._source_row)),
       (SELECT COALESCE(SUM(price), 0) FROM staging.order_items)
UNION ALL
SELECT 'freight total (accepted rows)',
       (SELECT COALESCE(SUM(CASE WHEN PG_INPUT_IS_VALID(r.freight_value, 'numeric') THEN r.freight_value::NUMERIC END), 0)
        FROM raw.order_items r
        WHERE NOT EXISTS (SELECT 1 FROM staging.record_issues i
                          WHERE i.source_table = 'raw.order_items' AND i.severity = 'REJECT' AND i.source_row = r._source_row)),
       (SELECT COALESCE(SUM(freight), 0) FROM staging.order_items)
UNION ALL
SELECT 'payment total (accepted rows)',
       (SELECT COALESCE(SUM(CASE WHEN PG_INPUT_IS_VALID(r.payment_value, 'numeric') THEN r.payment_value::NUMERIC END), 0)
        FROM raw.order_payments r
        WHERE NOT EXISTS (SELECT 1 FROM staging.record_issues i
                          WHERE i.source_table = 'raw.order_payments' AND i.severity = 'REJECT' AND i.source_row = r._source_row)),
       (SELECT COALESCE(SUM(payment_value), 0) FROM staging.order_payments)
