"""Loads the nine CSV files into the raw schema.

Run from the project folder:  python -m src.ingest

Each file is a full refresh inside one transaction: the old rows are removed
and the new rows loaded together, or nothing changes at all. Running it twice
therefore gives the same result as running it once.
"""

import csv
import logging
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from src.config import PROJECT_ROOT, ConfigError
from src.db import get_engine
from src.sources import SOURCES, Source

RAW_FOLDER = PROJECT_ROOT / "data" / "raw"
LOG_FILE = PROJECT_ROOT / "logs" / "ingest.log"
CHUNK_CHARACTERS = 1_000_000

# utf-8-sig reads normal UTF-8 and also removes the invisible marker (BOM)
# at the start of the category translation file.
ENCODING = "utf-8-sig"

log = logging.getLogger("ingest")


class IngestionError(Exception):
    """Raised when a file must not be loaded."""


def validate_file(path: Path, expected_columns: list[str]) -> None:
    """Stop early if the file is missing or its columns are not as expected."""
    if not path.is_file():
        raise IngestionError(f"File not found: {path.name}")

    with open(path, encoding=ENCODING, newline="") as file:
        actual = next(csv.reader(file), [])

    if actual != expected_columns:
        missing = [c for c in expected_columns if c not in actual]
        unexpected = [c for c in actual if c not in expected_columns]
        raise IngestionError(
            f"Columns changed in {path.name}. "
            f"Missing: {missing or 'none'}. Unexpected: {unexpected or 'none'}. "
            "If both are 'none', the order changed."
        )


def count_records(path: Path) -> int:
    """Count data records. A review can contain line breaks, so lines != records."""
    with open(path, encoding=ENCODING, newline="") as file:
        return sum(1 for _ in csv.reader(file)) - 1  # minus the header


def load_table(engine: Engine, table: str, path: Path, source: Source, expected: int) -> int:
    """Replace the table's contents with the file's contents, in one transaction."""
    columns = ", ".join(source.columns)
    with engine.begin() as connection:
        cursor = connection.connection.cursor()
        cursor.execute(f"TRUNCATE raw.{table} RESTART IDENTITY")

        with open(path, encoding=ENCODING, newline="") as file:
            file.readline()  # skip the header, already validated
            with cursor.copy(f"COPY raw.{table} ({columns}) FROM STDIN (FORMAT csv)") as copy:
                while chunk := file.read(CHUNK_CHARACTERS):
                    copy.write(chunk)

        loaded = cursor.rowcount
        if loaded != expected:
            # Raising inside the block cancels the TRUNCATE and the COPY.
            raise IngestionError(f"Row count mismatch: file {expected}, table {loaded}")
    return loaded


def write_audit_row(engine: Engine, row: dict) -> None:
    """Uses its own transaction, so a failed load still leaves a log entry."""
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO audit.ingestion_log
                    (execution_id, file_name, target_table, started_at, ended_at,
                     source_row_count, loaded_row_count, status, error_message)
                VALUES
                    (:execution_id, :file_name, :target_table, :started_at, :ended_at,
                     :source_row_count, :loaded_row_count, :status, :error_message)
            """),
            row,
        )


def ingest_file(engine: Engine, execution_id: uuid.UUID, table: str, source: Source,
                folder: Path = RAW_FOLDER) -> bool:
    """Validate, load and log one file. Returns True if it worked."""
    path = folder / source.file_name
    row = {
        "execution_id": execution_id,
        "file_name": source.file_name,
        "target_table": f"raw.{table}",
        "started_at": datetime.now(timezone.utc),
        "source_row_count": None,
        "loaded_row_count": 0,
        "status": "FAILED",
        "error_message": None,
    }
    try:
        validate_file(path, source.columns)
        row["source_row_count"] = count_records(path)
        row["loaded_row_count"] = load_table(
            engine, table, path, source, row["source_row_count"]
        )
        row["status"] = "SUCCESS"
    except (IngestionError, OSError, UnicodeDecodeError, csv.Error,
            psycopg.Error, SQLAlchemyError) as error:
        row["error_message"] = str(error)

    row["ended_at"] = datetime.now(timezone.utc)
    write_audit_row(engine, row)

    seconds = (row["ended_at"] - row["started_at"]).total_seconds()
    if row["status"] == "SUCCESS":
        log.info("OK      %-30s %9d rows  %6.2fs", table, row["loaded_row_count"], seconds)
        return True
    log.error("FAILED  %-30s %s", table, row["error_message"])
    return False


def main() -> int:
    LOG_FILE.parent.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_FILE, encoding="utf-8")],
    )
    execution_id = uuid.uuid4()
    log.info("Run %s started", execution_id)

    try:
        engine = get_engine()
        results = [ingest_file(engine, execution_id, t, s) for t, s in SOURCES.items()]
    except (ConfigError, SQLAlchemyError) as error:
        # The audit table itself is unreachable, so only the log file can record this.
        log.error("Run stopped: %s", error)
        return 1

    log.info("Run finished: %d of %d files loaded", sum(results), len(results))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
