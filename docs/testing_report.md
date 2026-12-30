# Testing report

Results are from 30 Dec 2026. The test environment is Linux with Python 3.12 and PostgreSQL 16. My laptop runs Windows with Python 3.12 and PostgreSQL 19.

## Automated tests

`python -m pytest` runs 31 tests. **All 31 passed, in the test environment and on my laptop.** 9 need no database. 22 run the real pipeline in a separate database, `olist_test`, on a few invented orders.

| Area | Tests | What they prove |
|---|---|---|
| Settings | 4 | Missing or wrong settings are named. Passwords never print |
| File checks | 5 | Missing files, and missing or reordered columns, are refused |
| Functional | 4 | Every table loads. Several items and payments do not multiply. The late rule is correct |
| Incremental | 5 | A rerun rewrites nothing. A delivered order is updated. Late arrivals are loaded |
| SCD Type 2 | 3 | History is kept. Old orders keep the old address. Two current versions are impossible |
| Data quality | 4 | Bad rows are set aside with a reason. Too many bad rows, repeated orders and wrong totals stop the run |
| Failures | 6 | See below |

## What happens when something breaks

| Failure | Result |
|---|---|
| A file is missing | The run stops. Raw and warehouse keep their data. The log names the file |
| A column is missing | The run stops. The log names the column |
| A row is invalid | It is set aside with a reason. The run continues while rejects stay below 1% |
| The load fails midway | Everything in that stage is undone, and the watermark does not move. The next run succeeds |
| The connection drops | The stage is tried again, up to 3 times |
| The database is off | The run ends with a clear message |
| Two runs start together | The second is refused |

## Reconciliation on the full dataset

All 20 totals match between raw, staging and warehouse, including GMV of 15,843,553.24 and payments of 16,008,872.12. See `docs/data_quality_report.md`.

## Dashboards

All 10 headline figures in Tableau match the SQL results in `docs/tableau_guide.md`.

## Incremental loading, simulated

`python -m src.demo_incremental` replays history in steps. This is a simulation from one historical snapshot, not a live feed.

| Step | New orders | Existing orders reloaded | Seconds, test environment |
|---|---|---|---|
| Everything in one load | 99,441 | 0 | 14.9 |
| Until 30 Jun 2018 | 86,617 | 0 | 14.0 |
| Until 31 Jul 2018 | 6,292 | 2,496 | 4.3 |
| Until 31 Aug 2018 | 6,512 | 2,992 | 4.2 |
| Until 31 Aug 2018, again | 0 | 0 | 2.6 |
| Until the last event | 20 | 716 | 3.2 |

Loading in steps gave **exactly the same content** as one load, in all five tables compared.

## Speed

Times in seconds.

| Stage | Test environment | My laptop, before the last speed fix |
|---|---|---|
| Ingest nine files, 1,550,922 rows | 2.4 to 2.8 | 9.2 to 10.9 |
| Build and check staging | 9.8 to 11.4 (before the fix: 15.9 to 16.6) | 84.3 to 85.6 |
| Warehouse, first load of 99,441 orders | 13.9 to 15.0 | 81.5 |
| Warehouse, nothing new | 2.3 to 3.2 | 34.4 |
| Whole pipeline, first load | 28.0 to 28.6 | 179.0 |
| Whole pipeline, nothing new | 14.5 to 16.7 | 128.2 |
| Each of the 18 analysis queries | 0.02 to 0.19 | not measured |

My laptop is several times slower. I have not found the cause. An earlier, simpler version took 20.6 s for staging and 14.9 s for the warehouse on the same laptop, so other programs or power settings may play a part.

On my laptop, the incremental demonstration took 76.8 s for one full load and 40.6 s for a month. The content was the same in all five tables.

## Defects found and fixed

| Defect | How it was found | Fix |
|---|---|---|
| One seller city still had an accent after cleaning | Checking the cleaned text for unexpected characters | The accent was stored as a separate character. Text is now normalized first |
| The second run did not finish: stopped after more than a minute | Running the pipeline twice | A subquery searched all reviews once for each order. Reviews are now added up once and joined. The stage takes under 3 seconds |
| Staging cleaned the city name on a million map points | Timing each SQL statement | There are only about 8,000 spellings, so each is cleaned once and joined. Staging fell from about 16 to 11 seconds in the test environment, with identical results |
| Tableau reported a missing filter field, one chart showed 100% for every category, and two lines had separate axes | Opening the workbook | The page filter and the top 10 filter now use separate fields. The running total now goes down the table. Both lines share one axis |
| A bad order would have blocked the whole load | Planting bad rows | Items, payments and reviews of a rejected order are now rejected with it |

## Not tested

- Data larger than this dataset.
- Several users at the same time.
- Tableau performance with many users.
