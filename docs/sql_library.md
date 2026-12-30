# SQL analytics library

18 business questions, answered from the warehouse. Each query is a file in `sql/analysis`.

Results are from the run of 30 Dec 2026 on the complete dataset. Amounts are in Brazilian reais (BRL). GMV means item price plus freight, for all order statuses, unless stated.

## Contents

| # | Question | SQL techniques |
|---|---|---|
| 01 | How are sales developing month by month? | CTE, LAG, date dimension |
| 02 | What exactly do we mean by "sales"? | FILTER, NULLIF |
| 03 | Is growth real, or only a seasonal effect? | Conditional aggregation |
| 04 | Where do our customers buy from? | Window over a grouped result |
| 05 | Which categories make most of our sales? | RANK, running total |
| 06 | What is the best seller inside each leading category? | ROW_NUMBER with PARTITION BY |
| 07 | Is the range made of steady sellers or one-off sales? | Two-level grouping, CASE |
| 08 | How dependent are we on a few sellers? | NTILE |
| 09 | Do sellers sit where the buyers are? | Two CTEs, FULL JOIN |
| 10 | How many customers come back? | Grouping by business key |
| 11 | How unequal is spending between customers? | NTILE, average per group |
| 12 | Do we deliver when we say we will? | Median, rate from true/false, one dimension joined three times |
| 13 | When did delivery performance break down? | Moving average, named window |
| 14 | Which states get the worst service? | HAVING |
| 15 | Do customers punish late delivery? | Pre-aggregation before a join |
| 16 | Are cancellations growing? | FILTER by quarter |
| 17 | How do customers pay? | Share of total |
| 18 | Do installments go with larger purchases? | CASE bands |

## Sales

### 01. Monthly GMV, orders and growth

**Question:** How are sales developing month by month?

```sql
WITH monthly AS (
    SELECT d.month_start, COUNT(*) AS orders, SUM(f.gmv) AS gmv
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
    WHERE d.is_complete_month
    GROUP BY d.month_start
)
SELECT TO_CHAR(month_start, 'YYYY-MM') AS month,
       orders,
       ROUND(gmv) AS gmv,
       ROUND(100 * (gmv / LAG(gmv) OVER (ORDER BY month_start) - 1), 1) AS growth_pct
FROM monthly
ORDER BY month_start;
```

**How it works:** The CTE adds up GMV per month. `LAG` then reads the previous month's value from the row above.

**Watch out:** The first and last months of the extract are incomplete, so they are left out. Otherwise September 2018 looks like a collapse.

| month | orders | gmv | growth_pct |
|---|---|---|---|
| 2017-01 | 800 | 137,188 |  |
| 2017-02 | 1,780 | 286,281 | 108.7 |
| 2017-03 | 2,682 | 432,049 | 50.9 |
| 2017-04 | 2,404 | 412,422 | -4.5 |
| 2017-05 | 3,700 | 586,191 | 42.1 |
| 2017-06 | 3,245 | 502,963 | -14.2 |
| 2017-07 | 4,026 | 584,972 | 16.3 |
| 2017-08 | 4,331 | 668,205 | 14.2 |
| 2017-09 | 4,285 | 720,399 | 7.8 |
| 2017-10 | 4,631 | 769,312 | 6.8 |
| 2017-11 | 7,544 | 1,179,144 | 53.3 |
| 2017-12 | 5,673 | 863,547 | -26.8 |
| 2018-01 | 7,269 | 1,107,302 | 28.2 |
| 2018-02 | 6,728 | 986,909 | -10.9 |
| 2018-03 | 7,211 | 1,155,127 | 17.0 |
| 2018-04 | 6,939 | 1,159,698 | 0.4 |
| 2018-05 | 6,873 | 1,149,782 | -0.9 |
| 2018-06 | 6,167 | 1,022,677 | -11.1 |
| 2018-07 | 6,292 | 1,058,728 | 3.5 |
| 2018-08 | 6,512 | 1,003,308 | -5.2 |

**What it means:** GMV grew fast through 2017, peaked in November 2017, and has been flat since January 2018, at about 1.0 to 1.2 million a month. The growth story ended in early 2018.

### 02. Four sales figures that are not the same

**Question:** What exactly do we mean by "sales"?

```sql
SELECT ROUND(SUM(item_value), 2)                               AS product_revenue,
       ROUND(SUM(gmv), 2)                                      AS gmv,
       ROUND(SUM(payment_value), 2)                            AS payment_value,
       ROUND(SUM(gmv) FILTER (WHERE status = 'delivered'), 2)  AS delivered_gmv,
       ROUND(SUM(gmv) / NULLIF(COUNT(*) FILTER (WHERE item_count > 0), 0), 2) AS average_order_value
FROM warehouse.fact_orders;
```

**How it works:** One pass over `fact_orders`, with `FILTER` to count only delivered orders in the last figure. `NULLIF` avoids dividing by zero.

**Watch out:** Recognized revenue is missing on purpose: it needs refunds, commission and accounting rules that Olist's data does not contain.

| product_revenue | gmv | payment_value | delivered_gmv | average_order_value |
|---|---|---|---|---|
| 13,591,643.70 | 15,843,553.24 | 16,008,872.12 | 15,419,773.75 | 160.58 |

**What it means:** The figures differ by up to 18 percent. A meeting where one person says "sales" and means payments will go wrong, so every report must name its figure.

### 03. Same months, year on year

**Question:** Is growth real, or only a seasonal effect?

```sql
SELECT d.month, MIN(d.month_name) AS month_name,
       ROUND(SUM(f.gmv) FILTER (WHERE d.year = 2017)) AS gmv_2017,
       ROUND(SUM(f.gmv) FILTER (WHERE d.year = 2018)) AS gmv_2018,
       ROUND(100 * (SUM(f.gmv) FILTER (WHERE d.year = 2018)
                  / SUM(f.gmv) FILTER (WHERE d.year = 2017) - 1), 1) AS growth_pct
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
WHERE d.is_complete_month AND d.month <= 8
GROUP BY d.month
ORDER BY d.month;
```

**How it works:** Conditional aggregation: each `SUM(...) FILTER` builds one column per year. January to August exist in both years, so the comparison is fair.

**Watch out:** Comparing all of 2017 with the eight months of 2018 would be wrong.

| month | month_name | gmv_2017 | gmv_2018 | growth_pct |
|---|---|---|---|---|
| 1 | January | 137,188 | 1,107,302 | 707.1 |
| 2 | February | 286,281 | 986,909 | 244.7 |
| 3 | March | 432,049 | 1,155,127 | 167.4 |
| 4 | April | 412,422 | 1,159,698 | 181.2 |
| 5 | May | 586,191 | 1,149,782 | 96.1 |
| 6 | June | 502,963 | 1,022,677 | 103.3 |
| 7 | July | 584,972 | 1,058,728 | 81.0 |
| 8 | August | 668,205 | 1,003,308 | 50.1 |

**What it means:** Year-on-year growth was still 50 percent in August 2018, but it shrank almost every month. Year-on-year figures hide the flat 2018 that the monthly view shows.

### 04. Sales by state

**Question:** Where do our customers buy from?

```sql
SELECT g.state,
       COUNT(*) AS orders,
       ROUND(SUM(f.gmv)) AS gmv,
       ROUND(100 * SUM(f.gmv) / SUM(SUM(f.gmv)) OVER (), 1) AS share_pct,
       ROUND(SUM(f.gmv) / NULLIF(COUNT(*) FILTER (WHERE f.item_count > 0), 0), 2) AS average_order_value
FROM warehouse.fact_orders f
JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key
GROUP BY g.state
ORDER BY gmv DESC
LIMIT 10;
```

**How it works:** `SUM(SUM(gmv)) OVER ()` is a window over the grouped result: the inner `SUM` is per state, the outer one is the grand total.

**Watch out:** The state comes from the order's delivery address, not the customer's latest address. People move.

| state | orders | gmv | share_pct | average_order_value |
|---|---|---|---|---|
| SP | 41,746 | 5,921,678 | 37.4 | 143.12 |
| RJ | 12,852 | 2,129,682 | 13.4 | 166.88 |
| MG | 11,635 | 1,856,161 | 11.7 | 160.79 |
| RS | 5,466 | 885,827 | 5.6 | 163.08 |
| PR | 5,045 | 800,935 | 5.1 | 160.25 |
| BA | 3,380 | 611,507 | 3.9 | 182.10 |
| SC | 3,637 | 610,214 | 3.9 | 168.94 |
| DF | 2,140 | 353,229 | 2.2 | 166.23 |
| GO | 2,020 | 347,707 | 2.2 | 173.25 |
| ES | 2,033 | 324,802 | 2.1 | 160.40 |

**What it means:** Three states bring 62.5 percent of GMV. Customers further away, such as in Bahia, place larger orders on average, so better delivery there could be worth more per order.

## Products

### 05. Category contribution (Pareto)

**Question:** Which categories make most of our sales?

```sql
WITH by_category AS (
    SELECT p.category, SUM(f.price) AS sales, COUNT(*) AS items
    FROM warehouse.fact_order_items f
    JOIN warehouse.dim_products p ON p.product_key = f.product_key
    GROUP BY p.category
)
SELECT RANK() OVER (ORDER BY sales DESC) AS position,
       category, items, ROUND(sales) AS sales,
       ROUND(100 * sales / SUM(sales) OVER (), 1) AS share_pct,
       ROUND(100 * SUM(sales) OVER (ORDER BY sales DESC) / SUM(sales) OVER (), 1) AS running_pct
FROM by_category
ORDER BY sales DESC
LIMIT 17;
```

**How it works:** A running total: `SUM(...) OVER (ORDER BY sales DESC)` adds each category to all larger ones.

**Watch out:** Uses item price without freight. Freight depends on weight and distance, not on what the category sells for.

| position | category | items | sales | share_pct | running_pct |
|---|---|---|---|---|---|
| 1 | health_beauty | 9,670 | 1,258,681 | 9.3 | 9.3 |
| 2 | watches_gifts | 5,991 | 1,205,006 | 8.9 | 18.1 |
| 3 | bed_bath_table | 11,115 | 1,036,989 | 7.6 | 25.8 |
| 4 | sports_leisure | 8,641 | 988,049 | 7.3 | 33.0 |
| 5 | computers_accessories | 7,827 | 911,954 | 6.7 | 39.7 |
| 6 | furniture_decor | 8,334 | 729,762 | 5.4 | 45.1 |
| 7 | cool_stuff | 3,796 | 635,291 | 4.7 | 49.8 |
| 8 | housewares | 6,964 | 632,249 | 4.7 | 54.4 |
| 9 | auto | 4,235 | 592,720 | 4.4 | 58.8 |
| 10 | garden_tools | 4,347 | 485,256 | 3.6 | 62.4 |
| 11 | toys | 4,117 | 483,947 | 3.6 | 65.9 |
| 12 | baby | 3,065 | 411,765 | 3.0 | 69.0 |
| 13 | perfumery | 3,419 | 399,125 | 2.9 | 71.9 |
| 14 | telephony | 4,545 | 323,668 | 2.4 | 74.3 |
| 15 | office_furniture | 1,691 | 273,961 | 2.0 | 76.3 |
| 16 | stationery | 2,517 | 230,943 | 1.7 | 78.0 |
| 17 | computers | 203 | 222,963 | 1.6 | 79.6 |

**What it means:** The top 8 categories make 54 percent of sales and the top 17 make 80 percent. No single category dominates, so the business does not depend on one.

### 06. Best product in each top category

**Question:** What is the best seller inside each leading category?

```sql
WITH ranked AS (
    SELECT p.category, p.product_id, SUM(f.price) AS sales, COUNT(*) AS items,
           SUM(SUM(f.price)) OVER (PARTITION BY p.category) AS category_sales,
           ROW_NUMBER() OVER (PARTITION BY p.category ORDER BY SUM(f.price) DESC, p.product_id) AS position
    FROM warehouse.fact_order_items f
    JOIN warehouse.dim_products p ON p.product_key = f.product_key
    GROUP BY p.category, p.product_id
)
SELECT category, LEFT(product_id, 8) AS product, items, ROUND(sales) AS sales,
       ROUND(100 * sales / category_sales, 1) AS share_of_category_pct
FROM ranked
WHERE position = 1
ORDER BY category_sales DESC
LIMIT 8;
```

**How it works:** `ROW_NUMBER` restarts for each category because of `PARTITION BY`. The outer query keeps number 1.

**Watch out:** A window function cannot be used in `WHERE`, because `WHERE` runs first. That is why it sits in a CTE.

| category | product | items | sales | share_of_category_pct |
|---|---|---|---|---|
| health_beauty | bb50f2e2 | 195 | 63,885 | 5.1 |
| watches_gifts | 53b36df6 | 323 | 37,683 | 3.1 |
| bed_bath_table | 99a4788c | 488 | 43,026 | 4.1 |
| sports_leisure | b4436da7 | 6 | 9,594 | 1.0 |
| computers_accessories | d1c42706 | 343 | 47,215 | 5.2 |
| furniture_decor | aca2eb7d | 527 | 37,609 | 5.2 |
| cool_stuff | 5f504b3a | 63 | 37,734 | 5.9 |
| housewares | 4aa6014e | 47 | 13,686 | 2.2 |

**What it means:** Even the best product holds only 1 to 6 percent of its category. In sports, the leader sold just 6 expensive items: ranking by sales and by quantity gives different winners.

### 07. How many products sell only once?

**Question:** Is the range made of steady sellers or one-off sales?

```sql
WITH per_product AS (
    SELECT product_key, COUNT(*) AS items, SUM(price) AS sales
    FROM warehouse.fact_order_items
    GROUP BY product_key
)
SELECT CASE WHEN items = 1 THEN '1 item'
            WHEN items <= 5 THEN '2 to 5'
            WHEN items <= 20 THEN '6 to 20'
            ELSE 'more than 20' END AS items_sold,
       COUNT(*) AS products,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS products_pct,
       ROUND(100 * SUM(sales) / SUM(SUM(sales)) OVER (), 1) AS sales_pct
FROM per_product
GROUP BY 1
ORDER BY MIN(items);
```

**How it works:** Two levels of grouping: first count sales per product, then count products per band. `CASE` creates the bands.

**Watch out:** Every product in this file has at least one sale. Products that never sold are not in the source, so we cannot count them.

| items_sold | products | products_pct | sales_pct |
|---|---|---|---|
| 1 item | 18,117 | 55.0 | 21.5 |
| 2 to 5 | 10,996 | 33.4 | 29.5 |
| 6 to 20 | 3,176 | 9.6 | 25.3 |
| more than 20 | 662 | 2.0 | 23.7 |

**What it means:** 55 percent of products sold exactly once, yet they bring 21.5 percent of sales. Stock planning per product is not realistic for them. Planning by category is.

## Sellers

### 08. Seller concentration

**Question:** How dependent are we on a few sellers?

```sql
WITH per_seller AS (
    SELECT seller_key, SUM(price) AS sales, COUNT(DISTINCT order_id) AS orders
    FROM warehouse.fact_order_items
    GROUP BY seller_key
), grouped AS (
    SELECT *, NTILE(10) OVER (ORDER BY sales DESC) AS decile FROM per_seller
)
SELECT decile, COUNT(*) AS sellers, ROUND(SUM(sales)) AS sales,
       ROUND(100 * SUM(sales) / SUM(SUM(sales)) OVER (), 1) AS share_pct,
       ROUND(100 * MAX(sales) / SUM(SUM(sales)) OVER (), 2) AS largest_seller_pct
FROM grouped
GROUP BY decile
ORDER BY decile;
```

**How it works:** `NTILE(10)` sorts sellers by sales and cuts them into ten equal groups.

**Watch out:** A large share for the top group is normal in a marketplace. What matters is whether one seller could hurt us, so the largest single seller is shown too.

| decile | sellers | sales | share_pct | largest_seller_pct |
|---|---|---|---|---|
| 1 | 310 | 9,183,175 | 67.6 | 1.69 |
| 2 | 310 | 2,060,449 | 15.2 | 0.07 |
| 3 | 310 | 1,033,680 | 7.6 | 0.03 |
| 4 | 310 | 550,185 | 4.0 | 0.02 |
| 5 | 310 | 328,924 | 2.4 | 0.01 |
| 6 | 309 | 202,310 | 1.5 | 0.01 |
| 7 | 309 | 116,479 | 0.9 | 0.00 |
| 8 | 309 | 66,790 | 0.5 | 0.00 |
| 9 | 309 | 36,033 | 0.3 | 0.00 |
| 10 | 309 | 13,618 | 0.1 | 0.00 |

**What it means:** The top tenth of sellers makes 67.6 percent of sales, but the largest single seller has only 1.69 percent. The risk is losing the top group, not losing one seller.

### 09. Sellers and buyers by state

**Question:** Do sellers sit where the buyers are?

```sql
WITH sold AS (
    SELECT s.state, SUM(f.price) AS sales, COUNT(DISTINCT s.seller_key) AS sellers
    FROM warehouse.fact_order_items f JOIN warehouse.dim_sellers s ON s.seller_key = f.seller_key
    GROUP BY s.state
), bought AS (
    SELECT g.state, SUM(f.price) AS sales
    FROM warehouse.fact_order_items f JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key
    GROUP BY g.state
)
SELECT COALESCE(sold.state, bought.state) AS state,
       COALESCE(sellers, 0) AS sellers,
       ROUND(100 * COALESCE(sold.sales, 0) / SUM(sold.sales) OVER (), 1) AS sold_from_pct,
       ROUND(100 * COALESCE(bought.sales, 0) / SUM(bought.sales) OVER (), 1) AS bought_from_pct
FROM sold FULL JOIN bought ON bought.state = sold.state
ORDER BY bought_from_pct DESC
LIMIT 8;
```

**How it works:** Two CTEs, one per point of view, joined on state. `FULL JOIN` keeps states that have only buyers or only sellers.

**Watch out:** Uses the seller's own stated location. 35 sellers give a state that does not match their zip prefix.

| state | sellers | sold_from_pct | bought_from_pct |
|---|---|---|---|
| SP | 1,849 | 64.4 | 38.3 |
| RJ | 171 | 6.2 | 13.4 |
| MG | 244 | 7.4 | 11.7 |
| RS | 129 | 2.8 | 5.5 |
| PR | 349 | 9.3 | 5.0 |
| BA | 19 | 2.1 | 3.8 |
| SC | 190 | 4.7 | 3.8 |
| GO | 40 | 0.5 | 2.2 |

**What it means:** São Paulo sells 64.4 percent but buys 38.3 percent. Rio de Janeiro buys twice what it sells. Recruiting sellers in Rio could shorten delivery there.

## Customers

### 10. Repeat purchase behaviour

**Question:** How many customers come back?

```sql
WITH per_person AS (
    SELECT c.customer_unique_id, COUNT(*) AS orders, SUM(f.gmv) AS gmv
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_customers c ON c.customer_key = f.customer_key
    GROUP BY c.customer_unique_id
)
SELECT CASE WHEN orders >= 3 THEN '3 or more' ELSE orders::TEXT END AS orders_placed,
       COUNT(*) AS people,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS people_pct,
       ROUND(100 * SUM(gmv) / SUM(SUM(gmv)) OVER (), 2) AS gmv_pct
FROM per_person
GROUP BY 1
ORDER BY 1;
```

**How it works:** Count orders per person, then count people per number of orders. Joins through `customer_unique_id`, because one person can have several versions (SCD Type 2).

**Watch out:** Counting with `customer_key` would treat a person who moved as two people. Counting with the source's `customer_id` would find no repeat customers at all.

| orders_placed | people | people_pct | gmv_pct |
|---|---|---|---|
| 1 | 93,099 | 96.88 | 94.18 |
| 2 | 2,745 | 2.86 | 5.03 |
| 3 or more | 252 | 0.26 | 0.79 |

**What it means:** Only 3.12 percent of customers bought again. Growth came almost entirely from new customers, which is expensive to sustain.

### 11. Customer value, by group

**Question:** How unequal is spending between customers?

```sql
WITH per_person AS (
    SELECT c.customer_unique_id, COUNT(*) AS orders, SUM(f.gmv) AS gmv
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_customers c ON c.customer_key = f.customer_key
    WHERE f.status = 'delivered'
    GROUP BY c.customer_unique_id
), grouped AS (
    SELECT *, NTILE(5) OVER (ORDER BY gmv DESC) AS spending_group FROM per_person
)
SELECT spending_group, COUNT(*) AS people,
       ROUND(AVG(gmv), 2) AS average_gmv, ROUND(MIN(gmv), 2) AS lowest_gmv,
       ROUND(100 * SUM(gmv) / SUM(SUM(gmv)) OVER (), 1) AS gmv_pct
FROM grouped
GROUP BY spending_group
ORDER BY spending_group;
```

**How it works:** `NTILE(5)` makes five equal groups by total spend. This is a **proxy** for lifetime value: past GMV only.

**Watch out:** This is not true lifetime value. It has no margin, no future orders and no acquisition cost, and recent customers had less time to buy.

| spending_group | people | average_gmv | lowest_gmv | gmv_pct |
|---|---|---|---|---|
| 1 | 18,672 | 442.03 | 208.54 | 53.5 |
| 2 | 18,672 | 165.14 | 132.64 | 20.0 |
| 3 | 18,672 | 108.48 | 87.35 | 13.1 |
| 4 | 18,671 | 70.49 | 55.24 | 8.5 |
| 5 | 18,671 | 39.68 | 9.59 | 4.8 |

**What it means:** The top fifth of customers brings 53.5 percent of GMV, mostly from one larger order. With so few repeat orders, this describes order size more than loyalty.

## Delivery

### 12. Delivery promise against reality

**Question:** Do we deliver when we say we will?

```sql
SELECT COUNT(*) AS delivered_orders,
       ROUND(AVG(delivery_days), 1) AS average_days,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY delivery_days) AS median_days,
       ROUND(AVG(e.full_date - p.full_date), 1) AS average_promised_days,
       ROUND(AVG(e.full_date - d.full_date), 1) AS average_days_early,
       ROUND(100 * AVG(is_late::INT), 2) AS late_pct
FROM warehouse.fact_orders f
JOIN warehouse.dim_date p ON p.date_key = f.purchase_date_key
JOIN warehouse.dim_date d ON d.date_key = f.delivered_date_key
JOIN warehouse.dim_date e ON e.date_key = f.estimated_date_key
WHERE f.is_late IS NOT NULL;
```

**How it works:** `AVG` of a true/false value turned into 1 and 0 gives a rate. `PERCENTILE_CONT` gives the median.

**Watch out:** Late means a later calendar day than promised. Comparing exact times gives 8.11%, because promised dates are stored as midnight.

| delivered_orders | average_days | median_days | average_promised_days | average_days_early | late_pct |
|---|---|---|---|---|---|
| 96,470 | 12.6 | 10.22 | 24.4 | 11.9 | 6.77 |

**What it means:** Customers are promised delivery in 24.4 days and get it in 12.6. The promise is very cautious. A shorter promise might sell more, but would raise the late rate, so it needs a test.

### 13. Late deliveries by purchase month

**Question:** When did delivery performance break down?

```sql
WITH monthly AS (
    SELECT d.month_start, COUNT(f.is_late) AS delivered, SUM(f.is_late::INT) AS late
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
    WHERE d.is_complete_month
    GROUP BY d.month_start
)
SELECT TO_CHAR(month_start, 'YYYY-MM') AS month, delivered, late,
       ROUND(100.0 * late / delivered, 1) AS late_pct,
       ROUND(100.0 * SUM(late) OVER recent / SUM(delivered) OVER recent, 1) AS three_month_late_pct
FROM monthly
WINDOW recent AS (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY month_start;
```

**How it works:** A three-month moving average: `ROWS BETWEEN 2 PRECEDING AND CURRENT ROW` limits the window to three rows.

**Watch out:** Grouped by the month of purchase, not of delivery. This answers "how were orders from this month treated?"

| month | delivered | late | late_pct | three_month_late_pct |
|---|---|---|---|---|
| 2017-01 | 750 | 22 | 2.9 | 2.9 |
| 2017-02 | 1,653 | 49 | 3.0 | 3.0 |
| 2017-03 | 2,546 | 116 | 4.6 | 3.8 |
| 2017-04 | 2,303 | 151 | 6.6 | 4.9 |
| 2017-05 | 3,545 | 106 | 3.0 | 4.4 |
| 2017-06 | 3,135 | 95 | 3.0 | 3.9 |
| 2017-07 | 3,872 | 108 | 2.8 | 2.9 |
| 2017-08 | 4,193 | 122 | 2.9 | 2.9 |
| 2017-09 | 4,150 | 182 | 4.4 | 3.4 |
| 2017-10 | 4,478 | 187 | 4.2 | 3.8 |
| 2017-11 | 7,288 | 904 | 12.4 | 8.0 |
| 2017-12 | 5,513 | 411 | 7.5 | 8.7 |
| 2018-01 | 7,069 | 403 | 5.7 | 8.6 |
| 2018-02 | 6,555 | 926 | 14.1 | 9.1 |
| 2018-03 | 7,003 | 1,328 | 19.0 | 12.9 |
| 2018-04 | 6,798 | 306 | 4.5 | 12.6 |
| 2018-05 | 6,749 | 443 | 6.6 | 10.1 |
| 2018-06 | 6,096 | 71 | 1.2 | 4.2 |
| 2018-07 | 6,156 | 208 | 3.4 | 3.8 |
| 2018-08 | 6,351 | 393 | 6.2 | 3.6 |

**What it means:** Late deliveries jumped in November 2017 (12.4 percent) and again in February and March 2018 (up to 19.0 percent). November had record order volume. The cause of the March peak is not in the data.

### 14. Delivery performance by state

**Question:** Which states get the worst service?

```sql
SELECT g.state, COUNT(*) AS delivered,
       ROUND(AVG(f.delivery_days), 1) AS average_days,
       ROUND(100 * AVG(f.is_late::INT), 1) AS late_pct,
       SUM(f.is_late::INT) AS late_orders
FROM warehouse.fact_orders f
JOIN warehouse.dim_geography g ON g.geography_key = f.geography_key
WHERE f.is_late IS NOT NULL
GROUP BY g.state
HAVING COUNT(*) >= 500
ORDER BY late_pct DESC
LIMIT 10;
```

**How it works:** `HAVING` filters groups after they are formed. `WHERE` could not, because the count does not exist yet.

**Watch out:** Small states jump around by chance, so only states with 500 or more deliveries are shown.

| state | delivered | average_days | late_pct | late_orders |
|---|---|---|---|---|
| MA | 717 | 21.6 | 17.4 | 125 |
| CE | 1,279 | 21.3 | 13.8 | 176 |
| BA | 3,256 | 19.3 | 12.2 | 396 |
| RJ | 12,350 | 15.3 | 12.1 | 1,495 |
| PA | 946 | 23.8 | 11.2 | 106 |
| ES | 1,995 | 15.8 | 10.7 | 214 |
| PB | 517 | 20.4 | 10.4 | 54 |
| MS | 701 | 15.6 | 9.7 | 68 |
| PE | 1,593 | 18.4 | 9.6 | 153 |
| SC | 3,546 | 15.0 | 8.2 | 291 |

**What it means:** Maranhão has the worst rate, 17.4 percent, but Rio de Janeiro has far more late orders: 1,495. Fixing Rio helps the most customers.

### 15. Late delivery and review scores

**Question:** Do customers punish late delivery?

```sql
WITH scores AS (
    SELECT order_id, AVG(score) AS score FROM warehouse.fact_reviews GROUP BY order_id
), timed AS (
    SELECT f.order_id, dd.full_date - e.full_date AS days_after_promise
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_date dd ON dd.date_key = f.delivered_date_key
    JOIN warehouse.dim_date e  ON e.date_key = f.estimated_date_key
    WHERE f.is_late IS NOT NULL
)
SELECT CASE WHEN days_after_promise <= 0 THEN '1. on time'
            WHEN days_after_promise <= 3 THEN '2. 1 to 3 days late'
            WHEN days_after_promise <= 7 THEN '3. 4 to 7 days late'
            ELSE '4. more than 7 days late' END AS arrival,
       COUNT(*) AS reviewed_orders,
       ROUND(AVG(score), 2) AS average_score,
       ROUND(100.0 * COUNT(*) FILTER (WHERE score <= 2) / COUNT(*), 1) AS low_score_pct
FROM timed JOIN scores USING (order_id)
GROUP BY 1
ORDER BY 1;
```

**How it works:** Reviews are averaged to one row per order first, because 547 orders have more than one review.

**Watch out:** This is a link, not proof of cause. Late orders may differ in other ways, such as distance or product.

| arrival | reviewed_orders | average_score | low_score_pct |
|---|---|---|---|
| 1. on time | 89,443 | 4.29 | 9.2 |
| 2. 1 to 3 days late | 1,852 | 3.29 | 32.2 |
| 3. 4 to 7 days late | 1,748 | 2.11 | 67.6 |
| 4. more than 7 days late | 2,781 | 1.70 | 79.2 |

**What it means:** Scores fall from 4.29 on time to 1.70 when more than a week late. The drop is already large after 1 to 3 days, so warning customers early may matter as much as speed.

### 16. Cancellation trend

**Question:** Are cancellations growing?

```sql
SELECT d.year || ' Q' || d.quarter AS quarter, COUNT(*) AS orders,
       COUNT(*) FILTER (WHERE f.status = 'canceled') AS canceled,
       ROUND(100.0 * COUNT(*) FILTER (WHERE f.status = 'canceled') / COUNT(*), 2) AS canceled_pct,
       COUNT(*) FILTER (WHERE f.status = 'unavailable') AS unavailable,
       ROUND(100.0 * COUNT(*) FILTER (WHERE f.status = 'unavailable') / COUNT(*), 2) AS unavailable_pct
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON d.date_key = f.purchase_date_key
WHERE d.is_complete_month
GROUP BY d.year, d.quarter
ORDER BY d.year, d.quarter;
```

**How it works:** Conditional counts with `FILTER`, by quarter.

**Watch out:** "Unavailable" is reported separately: the seller could not supply the item, which is a different problem from a customer cancelling.

| quarter | orders | canceled | canceled_pct | unavailable | unavailable_pct |
|---|---|---|---|---|---|
| 2017 Q1 | 5,262 | 53 | 1.01 | 87 | 1.65 |
| 2017 Q2 | 9,349 | 63 | 0.67 | 64 | 0.68 |
| 2017 Q3 | 12,642 | 75 | 0.59 | 122 | 0.97 |
| 2017 Q4 | 17,848 | 74 | 0.41 | 184 | 1.03 |
| 2018 Q1 | 21,208 | 133 | 0.63 | 95 | 0.45 |
| 2018 Q2 | 19,979 | 57 | 0.29 | 25 | 0.13 |
| 2018 Q3 | 12,804 | 125 | 0.98 | 25 | 0.20 |

**What it means:** Cancellations stay at or below about 1 percent and show no steady rise. Unavailable orders fell from 1.65 to 0.20 percent, so stock information improved. 2018 Q3 has only July and August.

## Payments

### 17. Payment method mix

**Question:** How do customers pay?

```sql
SELECT payment_type, COUNT(*) AS payments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS payments_pct,
       ROUND(SUM(payment_value)) AS value,
       ROUND(100 * SUM(payment_value) / SUM(SUM(payment_value)) OVER (), 1) AS value_pct,
       ROUND(AVG(payment_value), 2) AS average_payment
FROM warehouse.fact_payments
GROUP BY payment_type
ORDER BY value DESC;
```

**How it works:** A simple `GROUP BY` on `fact_payments`, the only table with the right grain for this.

**Watch out:** These are payments, not orders. One order can use a card and several vouchers.

| payment_type | payments | payments_pct | value | value_pct | average_payment |
|---|---|---|---|---|---|
| credit_card | 76,795 | 73.9 | 12,542,084 | 78.3 | 163.32 |
| boleto | 19,784 | 19.0 | 2,869,361 | 17.9 | 145.03 |
| voucher | 5,775 | 5.6 | 379,437 | 2.4 | 65.70 |
| debit_card | 1,529 | 1.5 | 217,990 | 1.4 | 142.57 |
| not_defined | 3 | 0.0 | 0 | 0.0 | 0.00 |

**What it means:** Credit cards bring 78.3 percent of payment value. Boleto, a payment slip, still brings 17.9 percent, so removing it would hurt.

### 18. Installments and basket size

**Question:** Do installments go with larger purchases?

```sql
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
```

**How it works:** `CASE` groups the number of installments. Only credit cards offer them.

**Watch out:** Larger baskets may lead people to choose installments, rather than installments leading to larger baskets.

| installments | payments | payments_pct | average_payment |
|---|---|---|---|
| 1 | 25,457 | 33.1 | 95.87 |
| 2 to 3 | 22,874 | 29.8 | 134.23 |
| 4 to 6 | 16,257 | 21.2 | 181.32 |
| 7 to 10 | 11,866 | 15.5 | 333.83 |
| more than 10 | 341 | 0.4 | 358.34 |

**What it means:** The average card payment rises from 96 BRL in one payment to 334 BRL with 7 to 10 installments. Installments matter for expensive items.
