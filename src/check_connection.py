"""Setup check: can Python talk to PostgreSQL?

Run from the project folder:  python -m src.check_connection
"""

import sys

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from src.config import ConfigError, get_database_url


def explain(error: OperationalError) -> str:
    """Turn a common PostgreSQL error into a plain next step."""
    message = str(error.orig).lower()
    if "password authentication failed" in message:
        return "Wrong user or password. Check DB_USER and DB_PASSWORD in .env."
    if "does not exist" in message:
        return "That database or user does not exist. Check DB_NAME and DB_USER in .env."
    if "refused" in message or "timeout" in message or "timed out" in message:
        return "Nothing answered. Is the PostgreSQL service running, and is DB_PORT right?"
    return "Unrecognised problem. Read the full message below."


def main() -> int:
    try:
        url = get_database_url()
    except ConfigError as error:
        print(f"CONFIG PROBLEM: {error}")
        return 1

    print(f"Connecting to {url.render_as_string(hide_password=True)}")
    engine = create_engine(url, connect_args={"connect_timeout": 5})

    try:
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT current_database(), current_user, version()")
            ).one()
    except OperationalError as error:
        print(f"CONNECTION FAILED: {explain(error)}")
        print(f"Full message: {error.orig}")
        return 1
    finally:
        engine.dispose()

    print("SUCCESS: Python is connected to PostgreSQL")
    print(f"  Database: {row[0]}")
    print(f"  User:     {row[1]}")
    print(f"  Version:  {row[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
