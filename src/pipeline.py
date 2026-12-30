"""Runs the whole pipeline with one command.

    python -m src.pipeline                      load only what is new or changed
    python -m src.pipeline --reset              rebuild the warehouse from the beginning
    python -m src.pipeline --full               compare every order again, keep all keys
    python -m src.pipeline --as-of 2018-06-30   simulate the end of that day

Stages: setup, ingest, staging (with quality checks), warehouse (with quality checks).
A failed stage stops the run. Every run and stage is recorded in the audit schema.
"""

import argparse
import logging
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from src.config import PROJECT_ROOT, ConfigError
from src.db import get_engine
from src.ingest import RAW_FOLDER, IngestionError, ingest_file
from src.quality import QualityError
from src.setup_database import SetupError, create_objects
from src.sources import SOURCES
from src.transform import ReconciliationError, WindowError, build_staging, build_warehouse

LOG_FILE = PROJECT_ROOT / "logs" / "pipeline.log"
LOCK_NUMBER = 20180830   # any fixed number, shared by all runs of this pipeline
MAX_ATTEMPTS = 3
WAIT_SECONDS = 2

EXPECTED_ERRORS = (ConfigError, SetupError, IngestionError, QualityError, ReconciliationError,
                   WindowError, psycopg.Error, SQLAlchemyError, OSError)

log = logging.getLogger("pipeline")


class AlreadyRunning(Exception):
    """Raised when another run holds the lock."""


def is_connection_problem(error: Exception) -> bool:
    """Only lost connections are worth retrying. A bad row will be bad again."""
    cause = error.orig if isinstance(error, DBAPIError) else error
    if not isinstance(cause, psycopg.OperationalError):
        return False
    return cause.sqlstate is None or cause.sqlstate.startswith(("08", "57P"))


def run_stage(engine: Engine, execution_id: uuid.UUID, stage: str, work):
    """Run one stage, retry lost connections, and record what happened.

    Retrying is safe because every stage is all-or-nothing and gives the same
    result when it is repeated.
    """
    started = datetime.now(timezone.utc)
    result, failure, attempt = None, None, 0
    while attempt < MAX_ATTEMPTS:
        attempt += 1
        failure = None
        try:
            result = work()
            break
        except EXPECTED_ERRORS as error:
            failure = error
            if not is_connection_problem(error) or attempt == MAX_ATTEMPTS:
                break
            log.warning("%-10s connection lost, trying again (%d of %d)", stage, attempt + 1, MAX_ATTEMPTS)
            time.sleep(WAIT_SECONDS * attempt)

    ended = datetime.now(timezone.utc)
    detail = str(failure) if failure else str(result)
    log.log(logging.ERROR if failure else logging.INFO, "%-10s %-7s %6.1fs  %s", stage,
            "FAILED" if failure else "OK", (ended - started).total_seconds(), detail)
    with engine.begin() as connection:
        connection.execute(
            text("""INSERT INTO audit.pipeline_stages
                    VALUES (:id, :stage, :started, :ended, :status, :attempts, :detail)"""),
            {"id": execution_id, "stage": stage, "started": started, "ended": ended,
             "status": "FAILED" if failure else "SUCCESS", "attempts": attempt, "detail": detail},
        )
    if failure:
        raise failure
    return result


def ingest_all(engine: Engine, execution_id: uuid.UUID, folder) -> str:
    failed = [s.file_name for t, s in SOURCES.items() if not ingest_file(engine, execution_id, t, s, folder)]
    if failed:
        raise IngestionError(f"Not loaded: {', '.join(failed)}. See audit.ingestion_log for the reasons.")
    return f"{len(SOURCES)} files loaded"


def run(engine: Engine, *, reset: bool = False, full: bool = False,
        as_of: datetime | None = None, folder=RAW_FOLDER) -> bool:
    """Run every stage in order. Returns True if all succeeded."""
    execution_id = uuid.uuid4()
    started = time.perf_counter()

    # A lock lives as long as its connection, so it is released even after a crash.
    with engine.connect() as lock:
        if not lock.execute(text("SELECT pg_try_advisory_lock(:n)"), {"n": LOCK_NUMBER}).scalar_one():
            raise AlreadyRunning("Another run is in progress.")
        try:
            create_objects(engine, reset_warehouse=reset)
            with engine.begin() as connection:
                # We hold the lock, so a run still marked RUNNING must have crashed.
                connection.execute(text("""UPDATE audit.pipeline_runs SET status = 'FAILED', ended_at = NOW(),
                    error_message = 'Interrupted before it finished' WHERE status = 'RUNNING'"""))
                connection.execute(
                    text("INSERT INTO audit.pipeline_runs (execution_id, status, mode) VALUES (:id, 'RUNNING', :mode)"),
                    {"id": execution_id, "mode": "full" if full or reset else "incremental"},
                )
            log.info("Run %s started", execution_id)

            load, failure = None, None
            try:
                run_stage(engine, execution_id, "ingest", lambda: ingest_all(engine, execution_id, folder))
                run_stage(engine, execution_id, "staging", lambda: build_staging(engine, execution_id))
                load = run_stage(engine, execution_id, "warehouse",
                                 lambda: build_warehouse(engine, execution_id, as_of, full))
            except EXPECTED_ERRORS as error:
                failure = error

            with engine.begin() as connection:
                connection.execute(
                    text("""UPDATE audit.pipeline_runs
                            SET ended_at = NOW(), status = :status, watermark_before = :before,
                                watermark_after = :after, new_orders = :new, reloaded_orders = :reloaded,
                                error_message = :error
                            WHERE execution_id = :id"""),
                    {"id": execution_id, "status": "FAILED" if failure else "SUCCESS",
                     "before": load.watermark_before if load else None,
                     "after": load.watermark_after if load else None,
                     "new": load.new_orders if load else None,
                     "reloaded": load.reloaded_orders if load else None,
                     "error": str(failure) if failure else None},
                )
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:n)"), {"n": LOCK_NUMBER})

    seconds = time.perf_counter() - started
    if failure:
        log.error("Run FAILED after %.1fs. The warehouse was not changed.", seconds)
        return False
    log.info("Run finished in %.1fs: %s, loaded until %s", seconds, load, load.watermark_after)
    return True


def end_of_day(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d") + timedelta(days=1, microseconds=-1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Olist pipeline")
    parser.add_argument("--reset", action="store_true", help="drop and rebuild the warehouse")
    parser.add_argument("--full", action="store_true", help="compare every order, not only changed ones")
    parser.add_argument("--as-of", type=end_of_day, metavar="YYYY-MM-DD", help="simulate the end of this day")
    options = parser.parse_args()

    LOG_FILE.parent.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_FILE, encoding="utf-8")],
    )
    try:
        return 0 if run(get_engine(), reset=options.reset, full=options.full, as_of=options.as_of) else 1
    except (AlreadyRunning, *EXPECTED_ERRORS) as error:
        log.error("Run could not start: %s", error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
