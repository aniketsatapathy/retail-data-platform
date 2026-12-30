"""Shows incremental loading by replaying history in monthly steps.

Run from the project folder, after the pipeline:  python -m src.demo_incremental

THIS IS A SIMULATION. Olist is one historical snapshot, not a live feed. Each
step loads what had happened by the end of a given day. Orders that were on the
way at one step, and delivered by the next, really are updated.

The warehouse is reset first and is complete again at the end.
"""

import sys
import time
import uuid

import psycopg
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from src.config import ConfigError
from src.db import get_engine
from src.pipeline import end_of_day
from src.setup_database import SetupError, create_objects
from src.transform import build_warehouse

STEPS = ["2018-06-30", "2018-07-31", "2018-08-31"]

# Business content only. Surrogate keys may differ between two builds, and that is fine.
FINGERPRINT = {
    "orders": """SELECT o.order_id, o.status, o.gmv, o.payment_value, o.delivery_days, o.is_late, o.has_date_issue,
                        c.customer_unique_id, c.zip_prefix, g.state
                 FROM warehouse.fact_orders o JOIN warehouse.dim_customers c USING (customer_key)
                 JOIN warehouse.dim_geography g USING (geography_key)""",
    "items": """SELECT i.order_id, i.order_item_id, p.product_id, s.seller_id, i.gmv, c.zip_prefix
                FROM warehouse.fact_order_items i JOIN warehouse.dim_products p USING (product_key)
                JOIN warehouse.dim_sellers s USING (seller_key) JOIN warehouse.dim_customers c USING (customer_key)""",
    "payments": "SELECT order_id, payment_sequential, payment_type, payment_value FROM warehouse.fact_payments",
    "reviews": "SELECT review_id, order_id, score, has_comment FROM warehouse.fact_reviews",
    "customer versions": """SELECT customer_unique_id, zip_prefix, valid_from, valid_to, is_current
                            FROM warehouse.dim_customers""",
}


def fingerprint(engine: Engine) -> dict:
    """One short code per table. Two equal codes mean the same content."""
    codes = {}
    with engine.begin() as connection:
        cursor = connection.connection.cursor()
        for name, query in FINGERPRINT.items():
            codes[name] = cursor.execute(
                f"SELECT COUNT(*), MD5(STRING_AGG(MD5(x::TEXT), '' ORDER BY MD5(x::TEXT))) FROM ({query}) x"
            ).fetchone()
    return codes


def load(engine: Engine, label: str, as_of=None):
    started = time.perf_counter()
    result = build_warehouse(engine, uuid.uuid4(), as_of)
    print(f"{label:<28}{result.new_orders:>10,}{result.reloaded_orders:>12,}"
          f"{time.perf_counter() - started:>9.1f}s")
    return result


def main() -> int:
    try:
        engine = get_engine()
        print("SIMULATION: replaying history in steps\n")
        print(f"{'Step':<28}{'New':>10}{'Reloaded':>12}{'Time':>10}")

        create_objects(engine, reset_warehouse=True)
        load(engine, "Everything in one load")
        one_load = fingerprint(engine)

        create_objects(engine, reset_warehouse=True)
        for day in STEPS:
            load(engine, f"Until {day}", end_of_day(day))
        load(engine, f"Until {STEPS[-1]}, again", end_of_day(STEPS[-1]))
        load(engine, "Until the last event")
        in_steps = fingerprint(engine)
    except (ConfigError, SetupError, psycopg.Error, SQLAlchemyError) as error:
        print(f"FAILED: {error}")
        return 1

    print("\nIs the result of loading in steps the same as one load?")
    for name, (rows, code) in one_load.items():
        print(f"  {'SAME' if in_steps[name] == (rows, code) else 'DIFFERENT':<10}{name:<20}{rows:>10,} rows")
    return 0 if one_load == in_steps else 1


if __name__ == "__main__":
    sys.exit(main())
