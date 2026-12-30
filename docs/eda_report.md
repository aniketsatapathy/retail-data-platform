# EDA report

Measured in `notebooks/01_eda.ipynb` on 30 Dec 2026. Amounts are in Brazilian reais (BRL).

## Data quality summary and staging rules

"Flag" means keep the row and mark it. "Reject" means move it to a reject table with the reason.

| # | Finding | Rows | Error or business fact? | Proposed staging rule |
|---|---|---|---|---|
| 1 | Orders with no delivery date | 2,965 | Mostly fact: 2,957 were not delivered | Keep as missing |
| 2 | Status delivered, but no delivery date | 8 | Error | Flag, leave out of delivery times |
| 3 | Delivery date, but another status | 6 | Unclear | Flag |
| 4 | Sent to carrier before approval | 1,359 | Unclear, may be a late system update | Flag |
| 5 | Sent to carrier before purchase | 166 | Error | Flag |
| 6 | Delivered before the carrier had it | 23 | Error | Flag |
| 7 | Orders with no items | 775 | Mostly fact: 767 unavailable or canceled | Keep |
| 8 | Order with no payment | 1 | Error | Flag |
| 9 | Products with no category | 610 | Missing information | Label "unknown" |
| 10 | Categories with no translation | 2 | Missing reference data | Add the translation ourselves, and document it |
| 11 | Products with zero weight | 4 | Error | Treat weight as missing |
| 12 | Repeated `review_id` | 814 | Source behaviour | Use `review_id` + `order_id` as the key |
| 13 | Payments of zero | 9 | Unclear | Flag |
| 14 | Payment type `not_defined` | 3 | Unclear | Keep as its own type |
| 15 | Payments with zero installments | 2 | Error | Flag |
| 16 | Exact repeats in geolocation | 261,831 | Source behaviour | Reduce to one row per zip prefix |
| 17 | Map points outside Brazil | 42 | Error | Reject |
| 18 | City spelled with and without accents | many | Formatting | Use one spelling |
| 19 | Customer rows whose zip is not in geolocation | 278 | Missing reference data | Keep, location unknown |

## Money: three figures that are not the same

| Term | Meaning here | Total |
|---|---|---|
| Product revenue | Item prices | 13,591,643.70 |
| GMV | Item prices + freight, all order statuses | 15,843,553.24 |
| Payment value | What customers paid | 16,008,872.12 |

**Recognized revenue** is an accounting figure. It needs refunds, Olist's commission and accounting rules. Olist's data has none of these, so we do not report it.

Some companies leave freight out of GMV. We include it, and say so wherever it appears.

Payments are 165,318.88 higher than GMV. Of this, 162,591.95 was paid on orders with no items.

## First business insights

| Finding | Evidence | Caution |
|---|---|---|
| Repeat buying is rare | 3.12% of people ordered more than once | Only covers about two years |
| Sales depend on few sellers | The top 10% of sellers make 67.5% of item sales | |
| Demand is concentrated | SP, RJ and MG place 66.6% of orders | Not adjusted for population |
| Late orders score lower | 2.27 against 4.29 out of 5 | A link, not proof of cause |
| Delivery averages 12.6 days | Median 10.2, so some very slow orders pull the average up | 96,470 delivered orders |
| 6.77% of deliveries are late | By calendar day. 8.11% if exact times are compared | State the definition |
