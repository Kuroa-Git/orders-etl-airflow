"""Daily order import: validate a CSV, then upsert valid orders."""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
from airflow.sdk import dag, task

# Makes the sibling src/ directory importable in a local Airflow container.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from orders_etl.storage import save_orders  # noqa: E402
from orders_etl.validation import load_and_validate_csv  # noqa: E402

CSV_PATH = PROJECT_ROOT / "data" / "orders.csv"


@dag(
    dag_id="orders_csv_to_postgres",
    description="Validate order rows from CSV and upsert them to PostgreSQL",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "trainee", "retries": 1, "retry_delay": timedelta(minutes=2)},
    tags=["training", "etl", "postgres"],
)
def orders_csv_to_postgres():
    @task
    def validate_csv() -> dict:
        result = load_and_validate_csv(CSV_PATH)
        rejected = [
            {"source_row": row.source_row, "order_id": row.order_id, "reason": row.reason}
            for row in result.rejected
        ]
        logging.info("CSV rows: accepted=%d rejected=%d", len(result.accepted), len(rejected))
        for row in rejected:
            logging.warning("Rejected CSV row: %s", row)

        # XCom carries JSON-safe records between tasks (avoid sending a DataFrame).
        records = result.accepted.copy()
        if not records.empty:
            records["created_at"] = records["created_at"].map(lambda value: value.isoformat())
            for column in ("unit_price", "total_amount"):
                records[column] = records[column].map(str)
        return {"orders": records.to_dict(orient="records"), "rejected": rejected}

    @task
    def persist_orders(payload: dict) -> dict:
        orders = pd.DataFrame(payload["orders"])
        if not orders.empty:
            orders["created_at"] = pd.to_datetime(orders["created_at"], utc=True)
            for column in ("unit_price", "total_amount"):
                orders[column] = orders[column].map(Decimal)
        counts = save_orders(orders)
        summary = {
            "accepted": len(orders),
            "rejected": len(payload["rejected"]),
            **counts,
        }
        logging.info("Orders ETL completed: %s", summary)
        return summary

    persist_orders(validate_csv())


orders_csv_to_postgres()
