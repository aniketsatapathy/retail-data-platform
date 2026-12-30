"""Reads database settings from environment variables.

Every other module asks this file for settings, so there is exactly one
place that knows how to find them, and no password appears in the code.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REQUIRED_SETTINGS = ["DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"]


class ConfigError(Exception):
    """Raised when a setting is missing or unusable."""


def get_database_url() -> URL:
    """Build the database address from the settings in .env."""
    load_dotenv(PROJECT_ROOT / ".env")

    missing = [name for name in REQUIRED_SETTINGS if not os.getenv(name)]
    if missing:
        raise ConfigError(
            f"Missing settings: {', '.join(missing)}. "
            "Copy .env.example to .env and fill it in."
        )

    port = os.environ["DB_PORT"]
    if not port.isdigit():
        raise ConfigError(f"DB_PORT must be a number, but it is '{port}'.")

    # URL.create handles special characters in the password (such as @ or /),
    # which would break an address assembled by joining strings.
    return URL.create(
        drivername="postgresql+psycopg",
        host=os.environ["DB_HOST"],
        port=int(port),
        database=os.environ["DB_NAME"],
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )
