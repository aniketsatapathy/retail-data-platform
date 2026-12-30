# Technical design

Status: built and tested.

```mermaid
flowchart TD
    CSV["9 Olist CSV files"] --> RAW

    subgraph PG["PostgreSQL database: olist_analytics"]
        RAW["raw schema<br/>exact copy of the source"]
        STG["staging schema<br/>typed, cleaned, checked"]
        REJ["staging.record_issues<br/>bad rows, with the reason"]
        GATE{"Quality checks<br/>pass?"}
        WH["warehouse schema<br/>facts and dimensions"]
        AUD["audit schema<br/>run log, check results, watermarks"]
        RAW --> STG
        STG --> REJ
        STG --> GATE
        GATE -- yes --> WH
        GATE -- "no, stop and report" --> AUD
        WH -. "reconcile totals" .-> AUD
    end

    WH --> SQL["SQL query library"]
    WH --> REP["reporting schema<br/>views for Tableau"]
    REP --> TAB["Tableau dashboards"]
    PY["Python pipeline<br/>starts each stage, logs to audit"] -.-> RAW
    PY -.-> STG
    PY -.-> WH
```

## In plain terms

Think of a retail distribution centre.

| Layer | Warehouse comparison | What it does here |
|---|---|---|
| raw | Goods-in dock: cartons are counted, not opened | Holds each CSV exactly as received, so we can always start again |
| staging | Inspection bench | Turns text into dates and numbers, fixes formats, sets bad rows aside with a reason |
| warehouse | Shelves arranged for picking | Facts (events we measure) and dimensions (who, what, where, when) |
| audit | The logbook | Records every run, row count and check result |
| reporting | The shop floor | Views for Tableau, one for each grain |

## Why each technology

| Tool | Reason | Alternative, and when I would choose it |
|---|---|---|
| Python | Reads files, coordinates steps, handles errors | Azure Data Factory, for many cloud sources and a low-code team |
| PostgreSQL | Free, runs on a laptop, strong SQL and constraints | Redshift or Synapse, when data outgrows one machine |
| SQLAlchemy + psycopg | psycopg talks to PostgreSQL; SQLAlchemy manages connections above it | psycopg alone, for a very small script |
| pytest | Proves the Python functions work, repeatably | dbt tests, when the transformations are mostly SQL |
| Tableau | Business users can explore the results | Power BI, in a Microsoft-based company |

## Design decisions the data forced

Every number here was measured from the CSV files in `data/raw`.

1. **Items and payments stay in separate fact tables.** Joining them on `order_id` raises the payment total from 16,008,872.12 to 20,308,134.71, because each payment repeats once per item.
2. **A customer is `customer_unique_id`.** There are 99,441 `customer_id` values, one per order, but only 96,096 real people.
3. **`review_id` cannot be a primary key.** 814 rows repeat an earlier `review_id`. The pair `review_id` + `order_id` is unique.
4. **Geolocation must be reduced to one row per zip prefix.** It has 1,000,163 rows for 19,015 prefixes. Joining it directly would multiply orders.
5. **Zip prefixes are text.** As numbers, they would lose their leading zeros.

## One run, step by step

`python -m src.pipeline` runs these stages. Each is one transaction, except ingest, which uses one for each file.

| Stage | Work | Stops the run if |
|---|---|---|
| setup | Takes a lock, creates missing tables and views | Another run is active |
| ingest | Loads nine files into raw | A file or column is missing, or counts differ |
| staging | Converts, cleans, checks. 11 totals and 23 quality checks | A total differs, or a critical check fails |
| warehouse | Finds changed orders and loads them. 9 totals and 6 quality checks | A total differs, or a critical check fails |

Raw and staging are rebuilt on every run, because each delivery is a complete snapshot. Only the warehouse is incremental.

## Incremental loading

The **watermark** in `audit.watermarks` says how far the warehouse is loaded.

1. An order is picked up if it is not in the warehouse yet, or if it was approved, shipped, delivered or reviewed after the watermark.
2. Picked orders are written with an upsert. Rows without a real change are left alone.
3. The watermark moves in the **same transaction** as the data. If the load fails, neither changes, and the next run repeats the same work.

**Late arrivals:** an order with an old date is still found, because it is missing from the warehouse.

**This is not CDC.** Change Data Capture reads every change from the source database's log, including deletions and corrections. We only see changes that leave a new timestamp.

## SCD Type 2 on customers

A person's address history is worked out from their orders. A different zip prefix starts a new version.

| | Real or simulated? |
|---|---|
| 250 people with more than one zip prefix, giving 256 ended versions | Real, from the source. It may be a second address and not a move |
| The change in `src/demo_scd2.py` | Simulated, and rolled back |

- Each version has `valid_from` (included), `valid_to` (not included) and `is_current`.
- An order joins to the version valid when it was placed.
- A unique index makes two current versions impossible.
- **Limit:** if an old order with a different address arrives late, it can break the chain of versions. A quality check detects this and stops the load. `--reset` rebuilds the history correctly.

## Retry

Only lost connections are retried, up to 3 times. A bad row would fail again, so it is not retried. Retrying is safe because a stage either completes or leaves nothing behind.

## A script collection or a pipeline?

| Scripts | This pipeline | Adding Airflow would bring |
|---|---|---|
| Run by hand, in an order you remember | One command, fixed order | A schedule |
| Fail halfway, with unclear state | All-or-nothing stages | Restart from one failed task, in a web page |
| No record | Every run, stage, check and total is stored | Alerts, history charts, many workers |

It is started by hand on one computer, and is not equal to a managed orchestration service.
