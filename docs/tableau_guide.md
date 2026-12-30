# Tableau guide

## Open the workbook

1. Run `python -m src.pipeline` first. It creates the `reporting` views.
2. Open `dashboards/olist_dashboards.twbx` and sign in as `olist_app`. The workbook reads live data and holds no password.

## Rebuild it from code

`dashboards/build_workbook.py` generates `olist_dashboards.twb`. Load that file with **File > Import Workbook** in an empty workbook, then save it under a new name. Use Import, not Open: Tableau refuses to open the generated file directly, although it follows the published file format.

**Two data sources, on purpose.** `Orders` has one row per order and `Order Items` one row per item. Do not join them: totals would multiply.

## The numbers must match

With no filters, each headline figure should equal the SQL result.

| Dashboard | Figure | SQL result |
|---|---|---|
| Executive | GMV | 15,843,553.24 (shown as 15.8M) |
| Executive | Orders | 99,441 |
| Executive | Average order value | 160.58 |
| Executive | Growth, Jan-Aug 2018 on 2017 | 139.4% |
| Product and Seller | Item sales | 13,591,644 |
| Product and Seller | Items sold | 112,650 |
| Product and Seller | Active sellers | 3,095 |
| Delivery | Late deliveries | 6.8% |
| Delivery | Average delivery days | 12.6 |
| Delivery | Canceled orders | 0.6% |

## The three dashboards

| | Executive Sales Overview | Product and Seller Performance | Delivery and Operations |
|---|---|---|---|
| **For** | Managing director, finance | Category and seller managers | Operations and logistics |
| **Decision** | Where to invest, what to expect | Which categories and sellers to support | Which states and months to fix |
| **Click to filter** | A state | A category | A state |

**Why these charts**

- **Lines** for months, because the eye follows change over time.
- **Sorted bars** for rankings, because lengths are easier to compare than pie slices.
- **Two lines on one axis** for promised and actual days. Both are days, so one axis is fair.
- **Trends use complete months only,** so the end of the extract does not look like a collapse.

## Demonstration script, 3 minutes

1. **Executive (1 min).** "GMV is 15.8 million, up 139 percent for January to August. But look at the line: it has been flat since January 2018. The growth figure alone would mislead you." Click **SP**.
2. **Product and Seller (45 s).** "No category has more than 10 percent of sales. The risk sits with sellers: the top tenth makes two thirds of sales." Click **Health Beauty**.
3. **Delivery (1 min 15 s).** "6.8 percent of orders arrive late, but the average hides March 2018, at 19 percent. We promise about 24 days and deliver in 12 or 13. By rate, Bahia and Rio are close. By number of late orders, Rio is where I would start."

If someone asks whether the numbers are right: "Every headline reconciles to the SQL library, and the pipeline stops if warehouse totals differ from the source."
