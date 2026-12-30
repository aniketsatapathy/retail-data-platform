"""Creates the database engine that the other modules share."""

from sqlalchemy import Engine, create_engine

from src.config import get_database_url


def get_engine() -> Engine:
    return create_engine(
        get_database_url(),
        connect_args={"connect_timeout": 5},
        pool_pre_ping=True,  # replace a dead connection before using it
    )
