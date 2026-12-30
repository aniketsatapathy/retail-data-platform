"""Shows SCD Type 2 with one SIMULATED address change, then undoes it.

Run from the project folder, after the pipeline:  python -m src.demo_scd2

The invented order and address exist only inside a transaction that is always
rolled back, so no fake data stays in the project.
"""

import sys

import psycopg
from sqlalchemy.exc import SQLAlchemyError

from src.config import ConfigError
from src.db import get_engine
from src.transform import get_watermark, load_window


def show(cursor, title: str, person: str) -> None:
    print(f"\n{title}")
    print(f"  {'key':>8}  {'zip':<6} {'city':<16} {'from':<11} {'to':<11} current")
    for key, zip_prefix, city, start, end, current in cursor.execute(
        """SELECT customer_key, zip_prefix, city, valid_from::DATE, LEAST(valid_to, '9999-12-31')::DATE, is_current
           FROM warehouse.dim_customers WHERE customer_unique_id = %s ORDER BY valid_from""", [person]
    ).fetchall():
        print(f"  {key:>8}  {zip_prefix:<6} {city:<16} {start} {end}  {'yes' if current else 'no'}")
    print("  Orders and the version each one uses:")
    for order, day, key, state in cursor.execute(
        """SELECT LEFT(f.order_id, 12), f.purchased_at::DATE, f.customer_key, c.state
           FROM warehouse.fact_orders f JOIN warehouse.dim_customers c USING (customer_key)
           WHERE c.customer_unique_id = %s ORDER BY f.purchased_at""", [person]
    ).fetchall():
        print(f"    {order}...  {day}  key {key}  {state}")


def main() -> int:
    try:
        with get_engine().connect() as connection:
            cursor = connection.connection.cursor()
            watermark = get_watermark(cursor)
            if watermark is None:
                print("Run the pipeline first: python -m src.pipeline")
                return 1

            # A person from Rio de Janeiro with one order and one address.
            person = cursor.execute("""
                SELECT c.customer_unique_id FROM warehouse.dim_customers c
                JOIN warehouse.fact_orders f USING (customer_key)
                WHERE c.state = 'RJ' AND c.city = 'rio de janeiro'
                GROUP BY c.customer_unique_id HAVING COUNT(*) = 1
                ORDER BY c.customer_unique_id LIMIT 1""").fetchone()[0]

            show(cursor, "BEFORE (real data)", person)

            print("\nSIMULATED: the same person orders again, now from Sao Paulo")
            cursor.execute(
                "INSERT INTO staging.customers VALUES ('simulated-customer', %s, '01310', 'sao paulo', 'SP')", [person])
            cursor.execute(
                """INSERT INTO staging.orders (order_id, customer_id, status, purchased_at, estimated_date)
                   VALUES ('simulated-order', 'simulated-customer', 'created',
                           %s::TIMESTAMP + INTERVAL '1 day', %s::DATE + 15)""", [watermark, watermark])
            until = cursor.execute("SELECT %s::TIMESTAMP + INTERVAL '2 days'", [watermark]).fetchone()[0]
            load_window(cursor, watermark, until, full=False)   # the pipeline's own code

            show(cursor, "AFTER (simulated)", person)
            connection.rollback()
            print("\nRolled back. The warehouse contains only real data again.")
    except (ConfigError, psycopg.Error, SQLAlchemyError) as error:
        print(f"FAILED: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
