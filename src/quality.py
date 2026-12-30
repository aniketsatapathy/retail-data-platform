"""The data quality framework: a list of checks, and one function that runs them.

To add a check, add an entry to CHECKS. Each query returns two numbers:
records tested, and records that broke the rule.

What happens when records fail depends on the severity:
    CRITICAL  the pipeline stops, and the warehouse keeps its previous data
    WARNING   the run continues, and the problem is reported
    INFO      a legitimate business exception. Counted, but not a problem
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import Engine, text


class QualityError(Exception):
    """Raised when a critical check fails."""


@dataclass(frozen=True)
class Check:
    name: str
    stage: str       # staging: before the warehouse load. warehouse: after it
    dimension: str
    severity: str
    impact: str      # what goes wrong downstream if this is ignored
    sql: str
    allowed_pct: float = 0.0


@dataclass(frozen=True)
class Result:
    check: Check
    tested: int
    failed: int

    @property
    def failure_pct(self) -> float:
        return round(100 * self.failed / self.tested, 3) if self.tested else 0.0

    @property
    def status(self) -> str:
        if self.failure_pct <= self.check.allowed_pct and (self.failed == 0 or self.check.allowed_pct):
            return "PASS"
        return {"CRITICAL": "FAIL", "WARNING": "WARN", "INFO": "NOTED"}[self.check.severity]


def count_where(table: str, broken: str) -> str:
    """Check every row of a table against one rule."""
    return f"SELECT COUNT(*), COUNT(*) FILTER (WHERE {broken}) FROM {table} t"


def duplicates(table: str, key: str) -> str:
    return f"SELECT COUNT(*), COUNT(*) - COUNT(DISTINCT ({key})) FROM {table}"


def unmatched(child: str, key: str, parent: str) -> str:
    return count_where(child, f"NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.{key} = t.{key})")


def flagged(table: str, reason: str) -> str:
    """Rows that staging marked for review."""
    return f"""SELECT (SELECT COUNT(*) FROM raw.{table}),
                      (SELECT COUNT(*) FROM staging.record_issues
                       WHERE source_table = 'raw.{table}' AND reason = '{reason}')"""


RAW_TABLES = ["customers", "sellers", "products", "orders", "order_items",
              "order_payments", "order_reviews", "geolocation"]

CHECKS = [
    # ---- Completeness
    Check("every raw table has rows", "staging", "Completeness", "CRITICAL", "Reports would be empty",
          "SELECT COUNT(*), COUNT(*) FILTER (WHERE n = 0) FROM (" + " UNION ALL ".join(
              f"SELECT COUNT(*) AS n FROM raw.{t}" for t in RAW_TABLES) + ") x"),
    Check("delivered orders have a delivery date", "staging", "Completeness", "WARNING",
          "Left out of delivery time and late rate",
          "SELECT COUNT(*), COUNT(*) FILTER (WHERE delivered_at IS NULL) FROM staging.orders WHERE status = 'delivered'"),
    Check("products have a category", "staging", "Completeness", "WARNING", "Sales appear under 'unknown'",
          count_where("staging.products", "category = 'unknown'")),
    Check("orders have a payment", "staging", "Completeness", "WARNING", "Payment total is slightly low",
          unmatched("staging.orders", "order_id", "staging.order_payments")),
    Check("orders have items", "staging", "Completeness", "INFO",
          "None: mostly unavailable or canceled orders. GMV is zero",
          unmatched("staging.orders", "order_id", "staging.order_items")),

    # ---- Uniqueness
    Check("order_id is unique", "staging", "Uniqueness", "CRITICAL", "Orders and GMV counted twice",
          duplicates("raw.orders", "order_id")),
    Check("order + item number is unique", "staging", "Uniqueness", "CRITICAL", "GMV counted twice",
          duplicates("raw.order_items", "order_id, order_item_id")),
    Check("order + payment number is unique", "staging", "Uniqueness", "CRITICAL", "Payments counted twice",
          duplicates("raw.order_payments", "order_id, payment_sequential")),
    Check("review_id is unique by itself", "staging", "Uniqueness", "INFO",
          "None: one review can cover several orders. The key is review_id + order_id",
          duplicates("raw.order_reviews", "review_id")),

    # ---- Referential integrity
    Check("orders have a known customer", "staging", "Referential integrity", "CRITICAL", "Customer counts are wrong",
          unmatched("staging.orders", "customer_id", "staging.customers")),
    Check("items have a known product", "staging", "Referential integrity", "WARNING", "Sales appear under 'unknown'",
          unmatched("staging.order_items", "product_id", "staging.products")),
    Check("items have a known seller", "staging", "Referential integrity", "WARNING", "Sales appear under 'unknown'",
          unmatched("staging.order_items", "seller_id", "staging.sellers")),
    Check("customer zip is in the map file", "staging", "Referential integrity", "WARNING", "Missing from maps",
          unmatched("staging.customers", "zip_prefix", "staging.zip_locations")),

    # ---- Validity
    Check("rejected rows stay below 1%", "staging", "Validity", "CRITICAL", "Too much data is missing to trust totals",
          "SELECT " + " + ".join(f"(SELECT COUNT(*) FROM raw.{t})" for t in RAW_TABLES)
          + ", (SELECT COUNT(*) FROM staging.record_issues WHERE severity = 'REJECT')", allowed_pct=1.0),
    Check("order status is a known value", "staging", "Validity", "WARNING", "Status filters miss orders",
          count_where("staging.orders", "status NOT IN ('created', 'approved', 'processing', 'invoiced', "
                                        "'shipped', 'delivered', 'canceled', 'unavailable')")),
    Check("payment type is a known value", "staging", "Validity", "WARNING", "Payment mix is slightly wrong",
          count_where("staging.order_payments",
                      "payment_type NOT IN ('credit_card', 'boleto', 'voucher', 'debit_card')")),
    Check("payments are above zero", "staging", "Validity", "WARNING", "Average payment is slightly low",
          flagged("order_payments", "payment of zero")),

    # ---- Consistency
    Check("carrier date is after purchase", "staging", "Consistency", "WARNING", "Handling time would be negative",
          flagged("orders", "sent to carrier before purchase")),
    Check("carrier date is after approval", "staging", "Consistency", "WARNING", "Handling time is unreliable",
          flagged("orders", "sent to carrier before approval")),
    Check("delivery date is after carrier date", "staging", "Consistency", "WARNING", "Transit time would be negative",
          flagged("orders", "delivered before the carrier had it")),
    Check("seller state matches the zip prefix", "staging", "Consistency", "WARNING", "Seller map is slightly wrong",
          flagged("sellers", "state does not match the zip prefix")),

    # ---- Freshness
    Check("every file was loaded in the last 24 hours", "staging", "Freshness", "WARNING", "Reports show old data",
          """SELECT 9, 9 - COUNT(DISTINCT file_name) FROM audit.ingestion_log
             WHERE status = 'SUCCESS' AND ended_at > NOW() - INTERVAL '24 hours'"""),

    # ---- Accepted business rules
    Check("order is paid within 1 BRL of its value", "staging", "Business rule", "WARNING",
          "Payments and GMV differ. Installment interest is a possible reason",
          """SELECT COUNT(*), COUNT(*) FILTER (WHERE ABS(paid - value) > 1)
             FROM (SELECT order_id, SUM(price + freight) AS value FROM staging.order_items GROUP BY order_id) i
             JOIN (SELECT order_id, SUM(payment_value) AS paid FROM staging.order_payments GROUP BY order_id) p
             USING (order_id)"""),

    # ---- After the warehouse load
    Check("one current version per customer", "warehouse", "Uniqueness", "CRITICAL", "Customers counted twice",
          """SELECT COUNT(*), COUNT(*) FILTER (WHERE n <> 1) FROM
             (SELECT COUNT(*) FILTER (WHERE is_current) AS n FROM warehouse.dim_customers
              GROUP BY customer_unique_id) x"""),
    Check("customer versions have no gap or overlap", "warehouse", "Consistency", "CRITICAL",
          "An order could match two versions, or none",
          """SELECT COUNT(*), COUNT(*) FILTER (WHERE next_from IS NOT NULL AND next_from <> valid_to) FROM
             (SELECT valid_to, LEAD(valid_from) OVER (PARTITION BY customer_unique_id ORDER BY valid_from) AS next_from
              FROM warehouse.dim_customers) x"""),
    Check("orders use the version valid at purchase", "warehouse", "Referential integrity", "CRITICAL",
          "Sales appear under the wrong address",
          """SELECT COUNT(*), COUNT(*) FILTER (WHERE f.purchased_at < c.valid_from OR f.purchased_at >= c.valid_to)
             FROM warehouse.fact_orders f JOIN warehouse.dim_customers c USING (customer_key)"""),
    Check("every item belongs to a loaded order", "warehouse", "Referential integrity", "CRITICAL",
          "Item and order totals disagree",
          unmatched("warehouse.fact_order_items", "order_id", "warehouse.fact_orders")),
    Check("order GMV equals the sum of its items", "warehouse", "Business rule", "CRITICAL",
          "Dashboards show two different GMV figures",
          """SELECT COUNT(*), COUNT(*) FILTER (WHERE f.gmv <> COALESCE(i.gmv, 0))
             FROM warehouse.fact_orders f
             LEFT JOIN (SELECT order_id, SUM(gmv) AS gmv FROM warehouse.fact_order_items GROUP BY order_id) i
             USING (order_id)"""),
    Check("facts have known dimension rows", "warehouse", "Completeness", "WARNING", "Sales appear under 'unknown'",
          count_where("warehouse.fact_order_items", "-1 IN (product_key, seller_key, customer_key, geography_key)")),
]


def run_checks(cursor, stage: str) -> list[Result]:
    """Run every check for one stage, using the caller's transaction."""
    results = []
    for check in CHECKS:
        if check.stage == stage:
            tested, failed = cursor.execute(check.sql).fetchone()
            results.append(Result(check, tested, failed))
    return results


def save_results(engine: Engine, execution_id: uuid.UUID, results: list[Result]) -> None:
    """Uses its own transaction, so results survive when a load is cancelled."""
    if not results:
        return
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO audit.quality_results
                    (execution_id, check_name, stage, dimension, severity, records_tested,
                     records_failed, failure_pct, status, impact)
                VALUES (:execution_id, :check_name, :stage, :dimension, :severity, :tested,
                        :failed, :pct, :status, :impact)
            """),
            [
                {"execution_id": execution_id, "check_name": r.check.name, "stage": r.check.stage,
                 "dimension": r.check.dimension, "severity": r.check.severity, "tested": r.tested,
                 "failed": r.failed, "pct": r.failure_pct, "status": r.status, "impact": r.check.impact}
                for r in results
            ],
        )


def stop_if_critical(results: list[Result]) -> None:
    broken = [f"{r.check.name} ({r.failed:,} of {r.tested:,})" for r in results if r.status == "FAIL"]
    if broken:
        raise QualityError(f"Critical quality checks failed: {'; '.join(broken)}")
