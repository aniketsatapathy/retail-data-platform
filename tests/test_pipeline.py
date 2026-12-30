"""Integration tests: Python, PostgreSQL and all the SQL working together."""

from datetime import datetime

import psycopg
import pytest

from src import pipeline, transform
from src.config import get_database_url
from src.db import get_engine

END_OF_JANUARY = datetime(2018, 1, 31, 23, 59, 59)
ALL_ROWS = """SELECT 'o', order_id, customer_key, xmin::TEXT FROM warehouse.fact_orders
              UNION ALL SELECT 'i', order_id || order_item_id, product_key, xmin::TEXT FROM warehouse.fact_order_items
              UNION ALL SELECT 'c', customer_unique_id, customer_key, xmin::TEXT FROM warehouse.dim_customers
              ORDER BY 1, 2, 3"""


# ---------- Functional

def test_first_run_loads_every_table(run_pipeline, query):
    assert run_pipeline()
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders") == 3
    assert query("SELECT COUNT(*) FROM warehouse.fact_order_items") == 4
    assert query("SELECT COUNT(*) FROM warehouse.fact_payments") == 4
    assert query("SELECT COUNT(*) FROM warehouse.fact_reviews") == 2


def test_several_items_and_payments_do_not_multiply(run_pipeline, query):
    run_pipeline()
    assert query("SELECT gmv, payment_value FROM warehouse.fact_orders WHERE order_id = 'o1'") == [(275, 275)]


def test_arriving_on_the_promised_day_is_not_late(run_pipeline, query):
    run_pipeline()
    assert query("SELECT order_id, is_late FROM warehouse.fact_orders ORDER BY 1") == [
        ("o1", False), ("o2", True), ("o3", None)]


def test_text_is_standardized(run_pipeline, query):
    run_pipeline()
    assert query("SELECT city FROM warehouse.dim_geography WHERE zip_prefix = '01310'") == "sao paulo"
    assert query("SELECT city FROM warehouse.dim_sellers WHERE seller_id = 's1'") == "sao paulo"
    assert query("SELECT category, weight_g FROM warehouse.dim_products WHERE product_id = 'p2'") == [("unknown", None)]


# ---------- Incremental loading

def test_rerun_rewrites_nothing(run_pipeline, query):
    run_pipeline()
    before = query(ALL_ROWS)      # xmin changes whenever PostgreSQL rewrites a row
    assert run_pipeline()
    assert query(ALL_ROWS) == before


def test_order_is_updated_when_it_is_delivered(run_pipeline, query):
    order = "SELECT status, is_late FROM warehouse.fact_orders WHERE order_id = 'o2'"
    run_pipeline(as_of=END_OF_JANUARY)
    assert query(order) == [("shipped", None)]

    run_pipeline()
    assert query(order) == [("delivered", True)]
    assert query("""SELECT new_orders, reloaded_orders FROM audit.pipeline_runs
                    ORDER BY started_at DESC LIMIT 1""") == [(1, 1)]


def test_loading_in_steps_equals_one_load(run_pipeline, query):
    content = """SELECT order_id, status, gmv, zip_prefix, valid_from FROM warehouse.fact_orders
                 JOIN warehouse.dim_customers USING (customer_key) ORDER BY 1"""
    run_pipeline(as_of=END_OF_JANUARY)
    run_pipeline()
    in_steps = query(content)
    run_pipeline(reset=True)
    assert query(content) == in_steps


def test_late_arriving_order_is_still_loaded(run_pipeline, source, query):
    run_pipeline()
    source.rows["orders"].append(["o0", "c0", "canceled", "2018-01-01 08:00:00", "", "", "", "2018-01-20 00:00:00"])
    source.rows["customers"].append(["c0", "carla", "01310", "sao paulo", "SP"])
    source.rows["order_payments"].append(["o0", "1", "boleto", "1", "5.00"])
    assert run_pipeline()
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders WHERE order_id = 'o0'") == 1


def test_going_back_in_time_is_refused(run_pipeline, query):
    run_pipeline()
    assert not run_pipeline(as_of=END_OF_JANUARY)
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders") == 3


# ---------- SCD Type 2

def test_address_change_creates_a_new_version(run_pipeline, query):
    run_pipeline(as_of=END_OF_JANUARY)
    run_pipeline()
    assert query("""SELECT state, valid_from::DATE::TEXT, valid_to::DATE::TEXT, is_current
                    FROM warehouse.dim_customers WHERE customer_unique_id = 'ana' ORDER BY valid_from""") == [
        ("SP", "1900-01-01", "2018-02-15", False),
        ("RJ", "2018-02-15", "9999-12-31", True)]


def test_old_orders_keep_the_old_address(run_pipeline, query):
    run_pipeline(as_of=END_OF_JANUARY)
    run_pipeline()
    assert query("""SELECT f.order_id, c.state FROM warehouse.fact_orders f
                    JOIN warehouse.dim_customers c USING (customer_key)
                    WHERE c.customer_unique_id = 'ana' ORDER BY 1""") == [("o1", "SP"), ("o3", "RJ")]


def test_database_refuses_two_current_versions(run_pipeline, engine):
    run_pipeline()
    with pytest.raises(psycopg.errors.UniqueViolation), engine.begin() as connection:
        connection.connection.cursor().execute(
            "UPDATE warehouse.dim_customers SET is_current = TRUE WHERE customer_unique_id = 'ana'")


# ---------- Data quality

def test_bad_rows_are_set_aside_with_a_reason(engine, source, query):
    source.rows["orders"].append(["o9", "c1", "created", "not a date", "", "", "", "2018-01-20 00:00:00"])
    source.rows["order_items"].append(["o2", "2", "p1", "s1", "2018-01-23 00:00:00", "-5", "1.00"])
    source.rows["order_reviews"].append(["r3", "o1", "9", "", "", "2018-01-11 00:00:00", "2018-01-12 09:00:00"])
    source.save()
    pipeline.ingest_all(engine, pipeline.uuid.uuid4(), source.folder)
    with engine.begin() as connection:
        connection.connection.cursor().execute(transform.read_sql("04_load_staging.sql"))
    assert query("SELECT record_key, reason FROM staging.record_issues WHERE severity = 'REJECT' ORDER BY 1") == [
        ("o2 / 2", "price or freight out of range"), ("o9", "invalid date"), ("r3 / o1", "score is not 1 to 5")]


def test_too_many_bad_rows_stop_the_run(run_pipeline, source, query):
    run_pipeline()
    source.rows["orders"].append(["o9", "c1", "created", "not a date", "", "", "", "2018-01-20 00:00:00"])
    assert not run_pipeline()       # 1 bad row in 24 is far above the 1% limit
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders") == 3
    assert query("SELECT check_name FROM audit.quality_results WHERE status = 'FAIL'") == "rejected rows stay below 1%"


def test_repeated_orders_stop_the_run(run_pipeline, source, query):
    source.rows["orders"].append(source.rows["orders"][0])
    assert not run_pipeline()
    assert query("SELECT COUNT(*) FROM audit.quality_results WHERE status = 'FAIL' AND check_name = 'order_id is unique'") == 1


def test_a_changed_total_is_caught(run_pipeline, engine, query):
    run_pipeline()
    with engine.begin() as connection:
        connection.connection.cursor().execute("UPDATE warehouse.fact_payments SET payment_value = 1 WHERE order_id = 'o2'")
    assert not run_pipeline()
    assert query("SELECT COUNT(*) FROM audit.reconciliation WHERE status = 'FAIL'") == 1


# ---------- Failures

def test_missing_file_stops_the_run_and_keeps_the_data(run_pipeline, engine, source, query):
    run_pipeline()
    source.path("sellers").unlink()
    assert not pipeline.run(engine, folder=source.folder)
    assert query("SELECT COUNT(*) FROM raw.sellers") == 1
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders") == 3
    assert "File not found" in query("SELECT error_message FROM audit.ingestion_log WHERE status = 'FAILED'")


def test_missing_column_stops_the_run(engine, source, query):
    path = source.path("order_items")
    path.write_text(path.read_text(encoding="utf-8").replace("price", "cost", 1), encoding="utf-8")
    assert not pipeline.run(engine, folder=source.folder)
    assert "price" in query("SELECT error_message FROM audit.ingestion_log WHERE status = 'FAILED'")


def test_failure_midway_changes_nothing_and_the_next_run_recovers(run_pipeline, query, monkeypatch):
    run_pipeline(as_of=END_OF_JANUARY)
    before = query("SELECT loaded_until FROM audit.watermarks")

    real = transform.read_sql
    monkeypatch.setattr(transform, "read_sql", lambda name: real(name) + (
        "; SELECT 1 / 0" if name == "07_load_warehouse.sql" else ""))
    assert not run_pipeline()
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders") == 2
    assert query("SELECT loaded_until FROM audit.watermarks") == before

    monkeypatch.setattr(transform, "read_sql", real)
    assert run_pipeline()
    assert query("SELECT COUNT(*) FROM warehouse.fact_orders") == 3


def test_lost_connection_is_retried(run_pipeline, query, monkeypatch):
    real, calls = pipeline.build_staging, []

    def unreliable(*arguments):
        calls.append(1)
        if len(calls) == 1:
            raise psycopg.OperationalError("connection lost")
        return real(*arguments)

    monkeypatch.setattr(pipeline, "build_staging", unreliable)
    assert run_pipeline()
    assert query("SELECT attempts FROM audit.pipeline_stages WHERE stage = 'staging'") == 2


def test_database_unavailable_gives_a_clean_failure(monkeypatch):
    get_database_url()                          # load .env before changing one setting
    monkeypatch.setenv("DB_PORT", "1")
    with pytest.raises(pipeline.EXPECTED_ERRORS):
        pipeline.run(get_engine())


def test_two_runs_at_once_are_refused(run_pipeline, test_engine):
    with test_engine.connect() as other:
        other.exec_driver_sql(f"SELECT pg_advisory_lock({pipeline.LOCK_NUMBER})")
        with pytest.raises(pipeline.AlreadyRunning):
            run_pipeline()
        other.exec_driver_sql(f"SELECT pg_advisory_unlock({pipeline.LOCK_NUMBER})")
