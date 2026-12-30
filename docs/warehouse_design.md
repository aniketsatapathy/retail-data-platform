# Warehouse design

A star schema: fact tables in the middle, dimensions around them.

```mermaid
erDiagram
    dim_customers ||--o{ fact_orders : ""
    dim_geography ||--o{ fact_orders : "sent to"
    dim_date      ||--o{ fact_orders : "purchased, delivered, promised"
    dim_products  ||--o{ fact_order_items : ""
    dim_sellers   ||--o{ fact_order_items : ""
    dim_customers ||--o{ fact_order_items : ""
    dim_geography ||--o{ fact_order_items : ""
    dim_date      ||--o{ fact_order_items : "purchased"
    dim_customers ||--o{ fact_payments : ""
    dim_geography ||--o{ fact_payments : ""
    dim_date      ||--o{ fact_payments : "purchased"
    dim_customers ||--o{ fact_reviews : ""
    dim_geography ||--o{ fact_reviews : ""
    dim_date      ||--o{ fact_reviews : "survey sent"
```

## Facts

| Table | Grain: one row = | Rows | Key | Measures |
|---|---|---|---|---|
| fact_orders | one order | 99,441 | `order_id` | item count, item value, freight, GMV, payment value, delivery days, late flag |
| fact_order_items | one item line in an order | 112,650 | `order_id` + `order_item_id` | price, freight, GMV |
| fact_payments | one payment towards an order | 103,886 | `order_id` + `payment_sequential` | payment value, installments |
| fact_reviews | one review of an order | 99,224 | `review_id` + `order_id` | score |

## Dimensions

Row counts include one "unknown" row, with key -1.

| Table | One row = | Rows | Source ID | Main attributes |
|---|---|---|---|---|
| dim_customers | one version of a person (SCD Type 2) | 96,353 | `customer_unique_id` | zip, city, state, valid from, valid to, is current |
| dim_products | one product | 32,952 | `product_id` | English category, size, weight |
| dim_sellers | one seller | 3,096 | `seller_id` | zip, city, state |
| dim_geography | one zip prefix | 19,169 | `zip_prefix` | city, state, latitude, longitude |
| dim_date | one day, 2016 to 2018 | 1,096 | `full_date` | month, quarter, weekday, complete month |

## Which table answers which question

| Question | Use | Not |
|---|---|---|
| Total GMV, average order value, late rate | fact_orders | |
| Sales by category or seller | fact_order_items | fact_orders, which has no product |
| Payment methods, installments | fact_payments | |
| Orders **and** payments together | fact_orders, which already has both totals per order | Joining fact_order_items to fact_payments |

## Decisions

1. **Four facts, because there are four grains.** Combining items and payments in one table counts payments more than once.
2. **fact_orders holds item and payment totals.** Each is added up to one row per order before the join, so comparing them is safe.
3. **dim_geography is justified.** Location belongs to the order, not only to the person: 39 people ordered from more than one state. Using the person's latest state would move their old sales.
4. **Surrogate keys.** They are small and quick to join, they do not depend on the source system, and SCD Type 2 needs them because one person can have several rows.
5. **Unknown rows (-1).** If a product is missing from the product file, its sale still counts.
6. **`order_id` stays in the facts** with no dimension of its own. This is called a degenerate dimension.
7. **fact_payments uses the purchase date,** because the source has no payment date.
8. **Upserts.** A rerun rewrites only the rows that changed, and keys stay the same.

## Known limitations

- To count people, count `customer_unique_id`, not `customer_key`. One person can have several versions.
- An upsert does not delete. If a row was loaded and later disappears from staging, the reconciliation check fails and stops the load, so a person must decide what to do.
- `is_complete_month` is fixed at January 2017 to August 2018, which fits this snapshot only.
- GMV includes every order status, canceled orders too. Filter on `status` when needed.
