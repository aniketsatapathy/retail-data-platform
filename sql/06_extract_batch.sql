-- Finds the orders to load in this run. Python creates batch_window first:
--   from_time  = the watermark: everything up to here is already loaded
--   to_time    = load what had happened by this moment
--   everything = TRUE for a full reload
--
-- The source has no "last updated" column. We use its event times instead:
-- if anything happened to an order inside the window, the order is reloaded.
--
-- When to_time is in the past, this shows each order AS IT WAS then: later events
-- are hidden. That is how we simulate data arriving over time from one snapshot.

CREATE TEMP TABLE batch_orders ON COMMIT DROP AS
WITH last_reviews AS (
    -- Added up once and joined, not looked up again for every order.
    SELECT r.order_id, MAX(r.answered_at) AS last_review_at
    FROM staging.order_reviews r CROSS JOIN batch_window w
    WHERE r.answered_at <= w.to_time
    GROUP BY r.order_id
), as_of AS (
    SELECT o.order_id, c.customer_unique_id, c.zip_prefix, o.purchased_at, o.estimated_date,
           CASE WHEN o.approved_at        <= w.to_time THEN o.approved_at        END AS approved_at,
           CASE WHEN o.sent_to_carrier_at <= w.to_time THEN o.sent_to_carrier_at END AS sent_to_carrier_at,
           CASE WHEN o.delivered_at       <= w.to_time THEN o.delivered_at       END AS delivered_at,
           CASE
               WHEN o.status = 'delivered' AND o.delivered_at > w.to_time THEN
                   CASE WHEN o.sent_to_carrier_at <= w.to_time THEN 'shipped'
                        WHEN o.approved_at <= w.to_time THEN 'approved'
                        ELSE 'created' END
               WHEN o.status = 'shipped' AND o.sent_to_carrier_at > w.to_time THEN 'approved'
               ELSE o.status
           END AS status,
           w.from_time, w.everything,
           lr.last_review_at
    FROM staging.orders o
    CROSS JOIN batch_window w
    LEFT JOIN staging.customers c ON c.customer_id = o.customer_id
    LEFT JOIN last_reviews lr ON lr.order_id = o.order_id
    WHERE o.purchased_at <= w.to_time
)
SELECT a.order_id, a.customer_unique_id, a.zip_prefix, a.purchased_at, a.delivered_at,
       a.estimated_date, a.status,
       f.order_id IS NULL AS is_new,
       COALESCE(a.sent_to_carrier_at < a.purchased_at, FALSE)
           OR COALESCE(a.sent_to_carrier_at < a.approved_at, FALSE)
           OR COALESCE(a.delivered_at < a.sent_to_carrier_at, FALSE)
           OR (a.status = 'delivered') <> (a.delivered_at IS NOT NULL) AS has_date_issue
FROM as_of a
LEFT JOIN warehouse.fact_orders f ON f.order_id = a.order_id
WHERE a.everything
   OR f.order_id IS NULL                -- new, including orders that arrive late
   OR a.approved_at        > a.from_time
   OR a.sent_to_carrier_at > a.from_time
   OR a.delivered_at       > a.from_time
   OR a.last_review_at     > a.from_time;

ANALYZE batch_orders;
