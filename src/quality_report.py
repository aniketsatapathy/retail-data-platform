"""Writes docs/data_quality_report.md from the latest pipeline run.

Run from the project folder, after the pipeline:  python -m src.quality_report
"""

import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.config import PROJECT_ROOT, ConfigError
from src.db import get_engine

REPORT = PROJECT_ROOT / "docs" / "data_quality_report.md"


def table(headers: list[str], rows: list) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)


def main() -> int:
    try:
        with get_engine().connect() as connection:
            run = connection.execute(text("""
                SELECT execution_id, started_at::TIMESTAMP(0) AS started FROM audit.pipeline_runs
                WHERE status = 'SUCCESS' ORDER BY started_at DESC LIMIT 1""")).first()
            if run is None:
                print("No successful run yet. Run: python -m src.pipeline")
                return 1
            checks = connection.execute(text("""
                SELECT dimension, check_name, severity, records_tested, records_tested - records_failed AS passed,
                       records_failed, failure_pct, status, impact
                FROM audit.quality_results WHERE execution_id = :id
                ORDER BY ARRAY_POSITION(ARRAY['FAIL', 'WARN', 'NOTED', 'PASS'], status), dimension, check_name"""),
                {"id": run.execution_id}).all()
            issues = connection.execute(text("""
                SELECT source_table, severity, reason, COUNT(*) FROM staging.record_issues
                GROUP BY 1, 2, 3 ORDER BY 2, 4 DESC""")).all()
            totals = connection.execute(text("""
                SELECT layer, check_name, expected, actual, status FROM audit.reconciliation
                WHERE execution_id = :id ORDER BY reconciliation_id"""), {"id": run.execution_id}).all()
    except (ConfigError, SQLAlchemyError) as error:
        print(f"FAILED: {error}")
        return 1

    count = {s: sum(c.status == s for c in checks) for s in ("PASS", "WARN", "NOTED", "FAIL")}
    REPORT.write_text(f"""# Data quality report

Written by `src/quality_report.py` from the run of {run.started}. Do not edit by hand.

**{len(checks)} checks: {count['PASS']} passed, {count['WARN']} warnings, {count['NOTED']} business exceptions, {count['FAIL']} critical failures.**

## Scorecard

{table(["Dimension", "Check", "Severity", "Tested", "Passed", "Failed", "Failed %", "Status", "Effect on reports"],
       [(c.dimension, c.check_name, c.severity, f"{c.records_tested:,}", f"{c.passed:,}", f"{c.records_failed:,}",
         f"{c.failure_pct:.3f}", c.status, c.impact) for c in checks])}

- **CRITICAL:** a failure stops the pipeline before the warehouse changes.
- **WARNING:** the run continues, and the problem is reported here.
- **INFO:** a legitimate business exception. An order canceled before it was filled has no items, and that is correct.

## Rows set aside or flagged

REJECT rows are kept out of staging. REVIEW rows are loaded, with a note. Both point back to the raw row.

{table(["Source", "Action", "Reason", "Rows"], [(i[0], i[1], i[2], f"{i[3]:,}") for i in issues])}

## Reconciliation between layers

{table(["Layer", "Total", "Expected", "Actual", "Status"],
       [(t.layer, t.check_name, f"{t.expected:,.2f}", f"{t.actual:,.2f}", t.status) for t in totals])}
""", encoding="utf-8")
    print(f"Wrote {REPORT.relative_to(PROJECT_ROOT)}: {len(checks)} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
