-- Payment method mix
-- How do customers pay?

SELECT payment_type, COUNT(*) AS payments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS payments_pct,
       ROUND(SUM(payment_value)) AS value,
       ROUND(100 * SUM(payment_value) / SUM(SUM(payment_value)) OVER (), 1) AS value_pct,
       ROUND(AVG(payment_value), 2) AS average_payment
FROM warehouse.fact_payments
GROUP BY payment_type
ORDER BY value DESC;
