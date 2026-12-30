# Retail Data Engineering & Analytics Platform

A data pipeline and analytics platform for a Brazilian online marketplace, built with Python, PostgreSQL and Tableau on the public Olist dataset.

Nine CSV files go in. A tested star schema, a data quality scorecard, 18 business analyses and three dashboards come out, with one command.

## The business problem

Orders, payments, deliveries and reviews sit in separate files. Totals do not agree, some records are wrong, and nobody can say how the business is doing. Joining the files directly even inflates payments by 27%, because orders can have several items and several payments.

## What I found

- Growth stopped: GMV has been flat since January 2018.
- Only 3.1% of customers ever ordered again.
- Late orders score 2.27 out of 5, orders on time 4.29.

More in [business insights](docs/business_insights.md).

## Dashboards

**Executive Sales Overview**

![Executive Sales Overview: GMV of 15.8 million, flat since January 2018](docs/images/dashboard_1_executive_sales.png)

**Product and Seller Performance**

![Product and Seller Performance: top categories, sellers and products](docs/images/dashboard_2_products_sellers.png)

**Delivery and Operations**

![Delivery and Operations: late deliveries peak at 19 percent in March 2018](docs/images/dashboard_3_delivery.png)

## Architecture

```mermaid
flowchart LR
    CSV["9 CSV files"] --> RAW["raw<br/>exact copy"]
    RAW --> STG["staging<br/>typed and checked"]
    STG --> WH["warehouse<br/>star schema"]
    WH --> REP["reporting views"]
    REP --> TAB["Tableau"]
    WH --> SQL["SQL library"]
    STG -.-> AUD["audit<br/>runs, checks, totals"]
    WH -.-> AUD
```

| Feature | How it works |
|---|---|
| **Star schema** | 4 facts and 5 dimensions, one grain per fact |
| **Data quality** | 29 checks. Critical failures stop the load. Bad rows are kept aside with a reason |
| **Reconciliation** | 20 row counts and money totals must match between layers |
| **Incremental loading** | A watermark finds new and changed orders. Reruns change nothing |
| **SCD Type 2** | Customer addresses keep their history. Orders point to the address valid at the time |
| **Safe failure** | Each stage is all-or-nothing. A failed run leaves the last good data in place |

## Technology

**Used:** Python 3.12, pandas, PostgreSQL, SQL, SQLAlchemy, psycopg, pytest, Tableau, Git.

**Not used, possible next steps:** Airflow, dbt, Docker, cloud storage and warehouses.

## Set it up

You need Python 3.12, PostgreSQL 16 or later, and Git. Commands are for Windows PowerShell.

```powershell
git clone https://github.com/aniketsatapathy/retail-data-platform.git
cd retail-data-platform
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

1. Download the [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and put the nine CSV files in `data/raw`.
2. Run the statements in `sql/00_create_database.sql` in pgAdmin, one at a time.
3. Copy `.env.example` to `.env` and enter the `olist_app` password you chose.

## Run it

| Command | What it does |
|---|---|
| `python -m src.pipeline` | Loads what is new or changed |
| `python -m src.pipeline --reset` | Rebuilds the warehouse from the beginning |
| `python -m pytest` | Runs the 31 tests |
| `python -m src.demo_incremental` | Replays history in steps (simulation) |
| `python -m src.demo_scd2` | Shows a simulated address change, then undoes it |
| `python -m src.quality_report` | Writes the data quality report |

Then open `dashboards/olist_dashboards.twbx` in Tableau 2026.2 or later and sign in as `olist_app`.

## Documentation

| Document | Contents |
|---|---|
| [Technical design](docs/architecture.md) | Layers, incremental loading, SCD Type 2, failure handling |
| [Warehouse design](docs/warehouse_design.md) | Star schema diagram, grain, decisions |
| [Data dictionary](docs/data_dictionary.md) | Source columns and how the files connect |
| [EDA report](docs/eda_report.md) | Problems found in the source, and what is done about each |
| [Data quality report](docs/data_quality_report.md) | Scorecard of the latest run |
| [SQL library](docs/sql_library.md) | 18 questions with query, result and meaning |
| [Business insights](docs/business_insights.md) | Findings, recommendations, limits |
| [Tableau guide](docs/tableau_guide.md) | Dashboards and control totals |
| [Testing report](docs/testing_report.md) | Tests, failures, speed, defects found |

## Known limitations

- Olist is one historical snapshot. Incremental loading is demonstrated by replaying it, and is **not** real-time.
- A second address may be a gift or a move. The source does not say.
- The source has no "last updated" column. A correction without a new event, such as an edited price, is only picked up with `--full`.
- Rows deleted from the source stop the run, and need `--reset`.
- It runs on one machine, started by hand. There is no scheduler or alerting.

## Possible next steps

| Need | Option |
|---|---|
| Scheduling, alerts, run history | Apache Airflow, with one task for each stage |
| SQL transformations with built-in tests and lineage | dbt |
| The same setup on every machine | Docker |
| Cloud | Files in S3 or Azure Blob Storage. Warehouse in Redshift or Synapse |

## Data

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). The files are not included here. Check the licence on the dataset page before using or sharing them.
