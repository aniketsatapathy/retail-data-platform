"""Creates the schemas, tables and views. Safe to run again: it keeps existing data.

Run from the project folder:  python -m src.setup_database
"""

import sys

import psycopg
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from src.config import PROJECT_ROOT, ConfigError
from src.db import get_engine

SCRIPTS = [
    "01_schemas_and_audit.sql",
    "02_raw_tables.sql",
    "03_staging_tables.sql",
    "05_warehouse_tables.sql",
    "08_reporting_views.sql",
]


class SetupError(Exception):
    """Raised when the database is not the one we expect."""


def create_objects(engine: Engine, reset_warehouse: bool = False) -> str:
    """Create everything in one transaction. Returns the database name.

    reset_warehouse drops the warehouse and its views first. Nothing is lost:
    both are rebuilt from staging. Raw, staging and the audit history stay.
    """
    with engine.begin() as connection:
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        if database == "postgres":
            raise SetupError("Still using the 'postgres' database. Set DB_NAME=olist_analytics in .env.")

        cursor = connection.connection.cursor()
        if reset_warehouse:
            cursor.execute("DROP SCHEMA IF EXISTS reporting, warehouse CASCADE")
        for name in SCRIPTS:
            cursor.execute((PROJECT_ROOT / "sql" / name).read_text(encoding="utf-8"))
        if reset_warehouse:
            cursor.execute("DELETE FROM audit.watermarks")
    return database


def main() -> int:
    try:
        database = create_objects(get_engine())
    except (ConfigError, SetupError, psycopg.Error, SQLAlchemyError) as error:
        print(f"SETUP FAILED: {error}")
        return 1
    print(f"Database '{database}' is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
