"""Shared setup for the integration tests.

They run in a separate database, olist_test, on a few invented orders, so they
can never touch olist_analytics. Without that database they are skipped.
"""

import csv
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from src import config, pipeline
from src.setup_database import create_objects
from src.sources import SOURCES

TEST_DATABASE = "olist_test"


@pytest.fixture(scope="session")
def test_engine():
    try:
        url = config.get_database_url().set(database=TEST_DATABASE)
        engine = create_engine(url, connect_args={"connect_timeout": 5})
        with engine.connect() as connection:
            assert connection.execute(text("SELECT current_database()")).scalar_one() == TEST_DATABASE
    except (config.ConfigError, OperationalError):
        pytest.skip(f"Database {TEST_DATABASE} is not available. See sql/00_create_database.sql")
    yield engine
    engine.dispose()


@pytest.fixture
def engine(test_engine, monkeypatch):
    """An empty database for every test."""
    monkeypatch.setattr(pipeline, "WAIT_SECONDS", 0)
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS raw, staging, warehouse, audit, reporting CASCADE"))
    create_objects(test_engine)
    return test_engine


@pytest.fixture
def source(tmp_path):
    """Nine small CSV files. Tests change source.rows, then call source.save()."""
    return FakeSource(tmp_path)


class FakeSource:
    def __init__(self, folder):
        self.folder = folder
        self.rows = {
            "customers": [
                ["c1", "ana", "01310", "São Paulo", "SP"],
                ["c2", "bruno", "20040", "rio de janeiro", "RJ"],
                ["c3", "ana", "20040", "rio de janeiro", "RJ"],      # Ana's second order: a new address
            ],
            "geolocation": [
                ["01310", "-23.56", "-46.65", "são paulo", "SP"],
                ["20040", "-22.90", "-43.18", "rio de janeiro", "RJ"],
            ],
            "sellers": [["s1", "01310", "sao paulo / sp", "SP"]],
            "products": [["p1", "beleza_saude", "10", "20", "1", "500", "10", "10", "10"],
                         ["p2", "", "", "", "", "0", "10", "10", "10"]],
            "product_category_name_translation": [["beleza_saude", "health_beauty"]],
            "orders": [
                ["o1", "c1", "delivered", "2018-01-05 10:00:00", "2018-01-05 11:00:00", "2018-01-07 10:00:00",
                 "2018-01-10 14:00:00", "2018-01-10 00:00:00"],      # arrived on the promised day
                ["o2", "c2", "delivered", "2018-01-20 10:00:00", "2018-01-20 11:00:00", "2018-01-25 10:00:00",
                 "2018-02-10 10:00:00", "2018-02-05 00:00:00"],      # late, and still on its way at the end of January
                ["o3", "c3", "canceled", "2018-02-15 10:00:00", "", "", "", "2018-03-01 00:00:00"],
            ],
            "order_items": [
                ["o1", "1", "p1", "s1", "2018-01-08 00:00:00", "100.00", "10.00"],
                ["o1", "2", "p1", "s1", "2018-01-08 00:00:00", "100.00", "10.00"],
                ["o1", "3", "p2", "s1", "2018-01-08 00:00:00", "50.00", "5.00"],
                ["o2", "1", "p1", "s1", "2018-01-23 00:00:00", "80.00", "20.00"],
            ],
            "order_payments": [
                ["o1", "1", "credit_card", "3", "200.00"], ["o1", "2", "voucher", "1", "75.00"],
                ["o2", "1", "boleto", "1", "100.00"], ["o3", "1", "credit_card", "1", "60.00"],
            ],
            "order_reviews": [
                ["r1", "o1", "5", "", "good\nfast", "2018-01-11 00:00:00", "2018-01-12 09:00:00"],
                ["r2", "o2", "1", "", "", "2018-02-11 00:00:00", "2018-02-12 09:00:00"],
            ],
        }
        self.save()

    def save(self):
        for table, definition in SOURCES.items():
            with open(self.folder / definition.file_name, "w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(definition.columns)
                writer.writerows(self.rows[table])

    def path(self, table):
        return self.folder / SOURCES[table].file_name


@pytest.fixture
def query(engine):
    def run(sql):
        with engine.connect() as connection:
            rows = connection.execute(text(sql)).fetchall()
        return rows[0][0] if len(rows) == 1 and len(rows[0]) == 1 else [tuple(r) for r in rows]
    return run


@pytest.fixture
def run_pipeline(engine, source):
    def run(**options):
        source.save()
        return pipeline.run(engine, folder=source.folder, **options)
    return run
