-- One schema per layer, so it is always clear how far data has been processed.
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS audit;

-- One row per file per run. Rows are only ever added, never overwritten.
CREATE TABLE IF NOT EXISTS audit.ingestion_log (
    log_id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    execution_id      UUID        NOT NULL,
    file_name         TEXT        NOT NULL,
    target_table      TEXT        NOT NULL,
    started_at        TIMESTAMPTZ NOT NULL,
    ended_at          TIMESTAMPTZ NOT NULL,
    source_row_count  BIGINT,
    loaded_row_count  BIGINT,
    status            TEXT        NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    error_message     TEXT
);

CREATE SCHEMA IF NOT EXISTS reporting;   -- views for Tableau

-- One row per pipeline run.
CREATE TABLE IF NOT EXISTS audit.pipeline_runs (
    execution_id     UUID PRIMARY KEY,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at         TIMESTAMPTZ,
    status           TEXT NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED')),
    mode             TEXT NOT NULL,            -- incremental or full
    watermark_before TIMESTAMP,
    watermark_after  TIMESTAMP,
    new_orders       INTEGER,
    reloaded_orders   INTEGER,
    error_message    TEXT
);

-- One row per stage of a run.
CREATE TABLE IF NOT EXISTS audit.pipeline_stages (
    execution_id  UUID        NOT NULL REFERENCES audit.pipeline_runs,
    stage         TEXT        NOT NULL,
    started_at    TIMESTAMPTZ NOT NULL,
    ended_at      TIMESTAMPTZ NOT NULL,
    status        TEXT        NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    attempts      INTEGER     NOT NULL,
    detail        TEXT,
    PRIMARY KEY (execution_id, stage)
);

-- How far the warehouse has been loaded. One row per pipeline.
CREATE TABLE IF NOT EXISTS audit.watermarks (
    pipeline     TEXT PRIMARY KEY,
    loaded_until TIMESTAMP   NOT NULL,
    execution_id UUID        NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- One row per quality check per run.
CREATE TABLE IF NOT EXISTS audit.quality_results (
    execution_id   UUID        NOT NULL,
    check_name     TEXT        NOT NULL,
    checked_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stage          TEXT        NOT NULL,
    dimension      TEXT        NOT NULL,
    severity       TEXT        NOT NULL,
    records_tested BIGINT      NOT NULL,
    records_failed BIGINT      NOT NULL,
    failure_pct    NUMERIC(7,3) NOT NULL,
    status         TEXT        NOT NULL CHECK (status IN ('PASS', 'NOTED', 'WARN', 'FAIL')),
    impact         TEXT        NOT NULL,
    PRIMARY KEY (execution_id, check_name)
);
