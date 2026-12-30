"""Builds staging from raw, and the warehouse from staging.

Each build is one transaction that loads, reconciles totals and runs quality
checks. If anything is wrong the transaction is cancelled, so a bad load never
replaces a good one. Check results are saved separately and survive.

Normally called by src/pipeline.py.
"""

import uuid
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import Engine, text

from src.config import PROJECT_ROOT
from src.quality import run_checks, save_results, stop_if_critical

PIPELINE = "olist_warehouse"
BEGINNING = datetime(1900, 1, 1)


class ReconciliationError(Exception):
    """Raised when totals differ between two layers."""


class WindowError(Exception):
    """Raised when asked to load a period that is already loaded."""


class LoadResult(NamedTuple):
    watermark_before: datetime | None
    watermark_after: datetime
    new_orders: int
    reloaded_orders: int

    def __str__(self) -> str:
        return f"{self.new_orders:,} new orders, {self.reloaded_orders:,} existing orders reloaded"


def read_sql(name: str) -> str:
    return (PROJECT_ROOT / "sql" / name).read_text(encoding="utf-8")


def save_checks(engine: Engine, execution_id: uuid.UUID, layer: str, checks: list) -> None:
    if not checks:
        return
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO audit.reconciliation
                    (execution_id, layer, check_name, expected, actual, status)
                VALUES (:execution_id, :layer, :check_name, :expected, :actual, :status)
            """),
            [
                {"execution_id": execution_id, "layer": layer, "check_name": name,
                 "expected": expected, "actual": actual,
                 "status": "PASS" if expected == actual else "FAIL"}
                for name, expected, actual in checks
            ],
        )


def stop_if_different(checks: list) -> None:
    failed = [name for name, expected, actual in checks if expected != actual]
    if failed:
        raise ReconciliationError(
            f"Totals do not match: {', '.join(failed)}. See audit.reconciliation. "
            "If source rows were corrected or removed, run the pipeline with --reset."
        )


def build_staging(engine: Engine, execution_id: uuid.UUID) -> str:
    checks, quality = [], []
    try:
        with engine.begin() as connection:
            cursor = connection.connection.cursor()
            cursor.execute(read_sql("04_load_staging.sql"))
            checks = cursor.execute(read_sql("reconcile_staging.sql")).fetchall()
            stop_if_different(checks)
            quality = run_checks(cursor, "staging")
            stop_if_critical(quality)
    finally:
        save_checks(engine, execution_id, "staging", checks)
        save_results(engine, execution_id, quality)
    warnings = sum(r.status == "WARN" for r in quality)
    return f"{len(checks)} totals match, {len(quality)} quality checks run, {warnings} warnings"


def get_watermark(cursor) -> datetime | None:
    row = cursor.execute(
        "SELECT loaded_until FROM audit.watermarks WHERE pipeline = %s", [PIPELINE]
    ).fetchone()
    return row[0] if row else None


def latest_event(cursor) -> datetime:
    """The last moment at which anything happened in the source data."""
    return cursor.execute("""
        SELECT GREATEST(MAX(purchased_at), MAX(approved_at), MAX(sent_to_carrier_at), MAX(delivered_at),
                        (SELECT MAX(answered_at) FROM staging.order_reviews))
        FROM staging.orders
    """).fetchone()[0]


def load_window(cursor, from_time: datetime, to_time: datetime, full: bool) -> tuple[int, int]:
    """Load the orders that changed in the window. Returns (new, reloaded)."""
    cursor.execute(
        """CREATE TEMP TABLE batch_window ON COMMIT DROP AS
           SELECT %s::TIMESTAMP AS from_time, %s::TIMESTAMP AS to_time, %s::BOOLEAN AS everything""",
        [from_time, to_time, full],
    )
    cursor.execute(read_sql("06_extract_batch.sql"))
    new, reloaded = cursor.execute(
        "SELECT COUNT(*) FILTER (WHERE is_new), COUNT(*) FILTER (WHERE NOT is_new) FROM batch_orders"
    ).fetchone()
    cursor.execute(read_sql("07_load_warehouse.sql"))
    return new, reloaded


def build_warehouse(engine: Engine, execution_id: uuid.UUID,
                    as_of: datetime | None = None, full: bool = False) -> LoadResult:
    checks, quality = [], []
    try:
        with engine.begin() as connection:
            cursor = connection.connection.cursor()
            before = get_watermark(cursor)
            until = as_of or max(latest_event(cursor), before or BEGINNING)
            if before and until < before:
                raise WindowError(
                    f"The warehouse is already loaded until {before}, which is after {until}. "
                    "Use --reset to start again."
                )
            new, reloaded = load_window(cursor, before or BEGINNING, until, full)

            checks = cursor.execute(read_sql("reconcile_warehouse.sql")).fetchall()
            stop_if_different(checks)
            quality = run_checks(cursor, "warehouse")
            stop_if_critical(quality)

            # Same transaction as the data: the watermark moves only if the load succeeds,
            # so a failed run is simply repeated from the same point.
            cursor.execute(
                """INSERT INTO audit.watermarks (pipeline, loaded_until, execution_id) VALUES (%s, %s, %s)
                   ON CONFLICT (pipeline) DO UPDATE SET loaded_until = EXCLUDED.loaded_until,
                       execution_id = EXCLUDED.execution_id, updated_at = NOW()""",
                [PIPELINE, until, execution_id],
            )
    finally:
        save_checks(engine, execution_id, "warehouse", checks)
        save_results(engine, execution_id, quality)
    return LoadResult(before, until, new, reloaded)
