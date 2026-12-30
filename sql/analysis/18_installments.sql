-- Installments and basket size
-- Do installments go with larger purchases?

SELECT CASE WHEN installments <= 1 THEN '1'
            WHEN installments <= 3 THEN '2 to 3'
            WHEN installments <= 6 THEN '4 to 6'
            WHEN installments <= 10 THEN '7 to 10'
            ELSE 'more than 10' END AS installments,
       COUNT(*) AS payments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS payments_pct,
       ROUND(AVG(payment_value), 2) AS average_payment
FROM warehouse.fact_payments
WHERE payment_type = 'credit_card'
GROUP BY 1
ORDER BY MIN(fact_payments.installments);
