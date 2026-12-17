"""PostgreSQL persistence for validated orders."""

from __future__ import annotations

import os
from decimal import Decimal

import pandas as pd
import psycopg

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    order_id BIGINT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL,
    customer_id BIGINT NOT NULL,
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(12, 2) NOT NULL CHECK (unit_price >= 0),
    status TEXT NOT NULL CHECK (status IN ('paid', 'shipped', 'cancelled')),
    total_amount NUMERIC(14, 2) NOT NULL CHECK (total_amount >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

UPSERT_SQL = """
INSERT INTO orders (
    order_id, created_at, customer_id, product, quantity,
    unit_price, status, total_amount, updated_at
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
ON CONFLICT (order_id) DO UPDATE SET
    created_at = EXCLUDED.created_at,
    customer_id = EXCLUDED.customer_id,
    product = EXCLUDED.product,
    quantity = EXCLUDED.quantity,
    unit_price = EXCLUDED.unit_price,
    status = EXCLUDED.status,
    total_amount = EXCLUDED.total_amount,
    updated_at = now()
RETURNING (xmax = 0) AS inserted
"""


def get_connection_string() -> str:
    """Read the PostgreSQL DSN from DATABASE_URL."""
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL environment variable is required")
    return dsn


def initialize_schema(connection: psycopg.Connection) -> None:
    """Create the destination table if it does not exist."""
    with connection.cursor() as cursor:
        cursor.execute(CREATE_TABLE_SQL)


def upsert_orders(connection: psycopg.Connection, orders: pd.DataFrame) -> dict[str, int]:
    """Insert or update rows and return inserted/updated counts.

    The transaction is committed only after all rows are processed. Any SQL
    error rolls back the batch when the connection context exits with error.
    """
    inserted = updated = 0
    with connection.cursor() as cursor:
        for order in orders.to_dict(orient="records"):
            result = cursor.execute(
                UPSERT_SQL,
                (
                    int(order["order_id"]), order["created_at"],
                    int(order["customer_id"]), str(order["product"]),
                    int(order["quantity"]), Decimal(order["unit_price"]),
                    str(order["status"]), Decimal(order["total_amount"]),
                ),
            ).fetchone()
            if result[0]:
                inserted += 1
            else:
                updated += 1
    return {"inserted": inserted, "updated": updated}


def save_orders(orders: pd.DataFrame, dsn: str | None = None) -> dict[str, int]:
    """Initialize schema and persist orders in one transaction."""
    dsn = dsn or get_connection_string()
    with psycopg.connect(dsn) as connection:
        initialize_schema(connection)
        counts = upsert_orders(connection, orders)
    return counts