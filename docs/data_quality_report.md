# Data quality report

Written by `src/quality_report.py` from the run of 2026-12-30 11:58:24. Do not edit by hand.

**29 checks: 16 passed, 11 warnings, 2 business exceptions, 0 critical failures.**

## Scorecard

| Dimension | Check | Severity | Tested | Passed | Failed | Failed % | Status | Effect on reports |
|---|---|---|---|---|---|---|---|---|
| Business rule | order is paid within 1 BRL of its value | WARNING | 98,665 | 98,416 | 249 | 0.252 | WARN | Payments and GMV differ. Installment interest is a possible reason |
| Completeness | delivered orders have a delivery date | WARNING | 96,478 | 96,470 | 8 | 0.008 | WARN | Left out of delivery time and late rate |
| Completeness | orders have a payment | WARNING | 99,441 | 99,440 | 1 | 0.001 | WARN | Payment total is slightly low |
| Completeness | products have a category | WARNING | 32,951 | 32,341 | 610 | 1.851 | WARN | Sales appear under 'unknown' |
| Consistency | carrier date is after approval | WARNING | 99,441 | 98,082 | 1,359 | 1.367 | WARN | Handling time is unreliable |
| Consistency | carrier date is after purchase | WARNING | 99,441 | 99,275 | 166 | 0.167 | WARN | Handling time would be negative |
| Consistency | delivery date is after carrier date | WARNING | 99,441 | 99,418 | 23 | 0.023 | WARN | Transit time would be negative |
| Consistency | seller state matches the zip prefix | WARNING | 3,095 | 3,060 | 35 | 1.131 | WARN | Seller map is slightly wrong |
| Referential integrity | customer zip is in the map file | WARNING | 99,441 | 99,162 | 279 | 0.281 | WARN | Missing from maps |
| Validity | payment type is a known value | WARNING | 103,886 | 103,883 | 3 | 0.003 | WARN | Payment mix is slightly wrong |
| Validity | payments are above zero | WARNING | 103,886 | 103,877 | 9 | 0.009 | WARN | Average payment is slightly low |
| Completeness | orders have items | INFO | 99,441 | 98,666 | 775 | 0.779 | NOTED | None: mostly unavailable or canceled orders. GMV is zero |
| Uniqueness | review_id is unique by itself | INFO | 99,224 | 98,410 | 814 | 0.820 | NOTED | None: one review can cover several orders. The key is review_id + order_id |
| Business rule | order GMV equals the sum of its items | CRITICAL | 99,441 | 99,441 | 0 | 0.000 | PASS | Dashboards show two different GMV figures |
| Completeness | every raw table has rows | CRITICAL | 8 | 8 | 0 | 0.000 | PASS | Reports would be empty |
| Completeness | facts have known dimension rows | WARNING | 112,650 | 112,650 | 0 | 0.000 | PASS | Sales appear under 'unknown' |
| Consistency | customer versions have no gap or overlap | CRITICAL | 96,353 | 96,353 | 0 | 0.000 | PASS | An order could match two versions, or none |
| Freshness | every file was loaded in the last 24 hours | WARNING | 9 | 9 | 0 | 0.000 | PASS | Reports show old data |
| Referential integrity | every item belongs to a loaded order | CRITICAL | 112,650 | 112,650 | 0 | 0.000 | PASS | Item and order totals disagree |
| Referential integrity | items have a known product | WARNING | 112,650 | 112,650 | 0 | 0.000 | PASS | Sales appear under 'unknown' |
| Referential integrity | items have a known seller | WARNING | 112,650 | 112,650 | 0 | 0.000 | PASS | Sales appear under 'unknown' |
| Referential integrity | orders have a known customer | CRITICAL | 99,441 | 99,441 | 0 | 0.000 | PASS | Customer counts are wrong |
| Referential integrity | orders use the version valid at purchase | CRITICAL | 99,441 | 99,441 | 0 | 0.000 | PASS | Sales appear under the wrong address |
| Uniqueness | one current version per customer | CRITICAL | 96,097 | 96,097 | 0 | 0.000 | PASS | Customers counted twice |
| Uniqueness | order + item number is unique | CRITICAL | 112,650 | 112,650 | 0 | 0.000 | PASS | GMV counted twice |
| Uniqueness | order + payment number is unique | CRITICAL | 103,886 | 103,886 | 0 | 0.000 | PASS | Payments counted twice |
| Uniqueness | order_id is unique | CRITICAL | 99,441 | 99,441 | 0 | 0.000 | PASS | Orders and GMV counted twice |
| Validity | order status is a known value | WARNING | 99,441 | 99,441 | 0 | 0.000 | PASS | Status filters miss orders |
| Validity | rejected rows stay below 1% | CRITICAL | 1,550,851 | 1,550,809 | 42 | 0.003 | PASS | Too much data is missing to trust totals |

- **CRITICAL:** a failure stops the pipeline before the warehouse changes.
- **WARNING:** the run continues, and the problem is reported here.
- **INFO:** a legitimate business exception. An order canceled before it was filled has no items, and that is correct.

## Rows set aside or flagged

REJECT rows are kept out of staging. REVIEW rows are loaded, with a note. Both point back to the raw row.

| Source | Action | Reason | Rows |
|---|---|---|---|
| raw.geolocation | REJECT | point is outside Brazil | 42 |
| raw.orders | REVIEW | sent to carrier before approval | 1,359 |
| raw.orders | REVIEW | sent to carrier before purchase | 166 |
| raw.sellers | REVIEW | state does not match the zip prefix | 35 |
| raw.orders | REVIEW | delivered before the carrier had it | 23 |
| raw.order_payments | REVIEW | payment of zero | 9 |
| raw.orders | REVIEW | delivered, but no delivery date | 8 |
| raw.orders | REVIEW | delivery date, but another status | 6 |
| raw.products | REVIEW | weight of zero, treated as missing | 4 |
| raw.order_payments | REVIEW | zero installments | 2 |
| raw.sellers | REVIEW | city could not be read | 2 |
| raw.orders | REVIEW | no payment recorded | 1 |

## Reconciliation between layers

| Layer | Total | Expected | Actual | Status |
|---|---|---|---|---|
| staging | customers rows | 99,441.00 | 99,441.00 | PASS |
| staging | sellers rows | 3,095.00 | 3,095.00 | PASS |
| staging | products rows | 32,951.00 | 32,951.00 | PASS |
| staging | orders rows | 99,441.00 | 99,441.00 | PASS |
| staging | order_items rows | 112,650.00 | 112,650.00 | PASS |
| staging | order_payments rows | 103,886.00 | 103,886.00 | PASS |
| staging | order_reviews rows | 99,224.00 | 99,224.00 | PASS |
| staging | geolocation points | 1,000,163.00 | 1,000,163.00 | PASS |
| staging | item price total (accepted rows) | 13,591,643.70 | 13,591,643.70 | PASS |
| staging | freight total (accepted rows) | 2,251,909.54 | 2,251,909.54 | PASS |
| staging | payment total (accepted rows) | 16,008,872.12 | 16,008,872.12 | PASS |
| warehouse | orders | 99,441.00 | 99,441.00 | PASS |
| warehouse | order items | 112,650.00 | 112,650.00 | PASS |
| warehouse | payments | 103,886.00 | 103,886.00 | PASS |
| warehouse | reviews | 99,224.00 | 99,224.00 | PASS |
| warehouse | people | 96,096.00 | 96,096.00 | PASS |
| warehouse | GMV, from fact_order_items | 15,843,553.24 | 15,843,553.24 | PASS |
| warehouse | GMV, from fact_orders | 15,843,553.24 | 15,843,553.24 | PASS |
| warehouse | payment value, from fact_payments | 16,008,872.12 | 16,008,872.12 | PASS |
| warehouse | payment value, from fact_orders | 16,008,872.12 | 16,008,872.12 | PASS |
