"""Read and validate order records from a CSV file."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = {
    "order_id", "created_at", "customer_id", "product",
    "quantity", "unit_price", "status",
}
ALLOWED_STATUSES = {"paid", "shipped", "cancelled"}


@dataclass(frozen=True)
class RejectedRow:
    source_row: int
    order_id: str | None
    reason: str


@dataclass
class ValidationResult:
    accepted: pd.DataFrame
    rejected: list[RejectedRow]


def _positive_int(value: str, field: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an integer") from exc
    if parsed <= 0:
        raise ValueError(f"{field} must be greater than zero")
    return parsed


def _money(value: str) -> Decimal:
    try:
        parsed = Decimal(value)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("unit_price must be a number") from exc
    if not parsed.is_finite() or parsed < 0:
        raise ValueError("unit_price must be a finite non-negative number")
    return parsed.quantize(Decimal("0.01"))


def load_and_validate_csv(path: str | Path) -> ValidationResult:
    """Return valid orders and row-level rejection reasons.

    Missing/empty input or missing columns is a batch-level error. Invalid
    individual rows are rejected without stopping the rest of the batch.
    """
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"Input file is missing or empty: {path}")

    # Keep values as strings: this preserves identifiers and exact money text.
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = REQUIRED_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    if frame.empty:
        raise ValueError("Input CSV has a header but no data rows")

    accepted: list[dict[str, object]] = []
    rejected: list[RejectedRow] = []
    seen_ids: set[str] = set()

    for index, row in frame.iterrows():
        source_row = int(index) + 2  # CSV header is line 1.
        values = {column: str(row[column]).strip() for column in REQUIRED_COLUMNS}
        raw_id = values["order_id"] or None
        try:
            if not values["order_id"]:
                raise ValueError("order_id is required")
            if values["order_id"] in seen_ids:
                raise ValueError("duplicate order_id (first occurrence is kept)")
            seen_ids.add(values["order_id"])

            order_id = _positive_int(values["order_id"], "order_id")
            customer_id = _positive_int(values["customer_id"], "customer_id")
            quantity = _positive_int(values["quantity"], "quantity")
            if not values["created_at"]:
                raise ValueError("created_at is required")
            timestamp = pd.to_datetime(values["created_at"], errors="raise", utc=True)
            if not values["product"]:
                raise ValueError("product is required")
            if values["status"] not in ALLOWED_STATUSES:
                raise ValueError(f"status must be one of {sorted(ALLOWED_STATUSES)}")
            unit_price = _money(values["unit_price"])

            accepted.append({
                "order_id": order_id,
                "created_at": timestamp.to_pydatetime(),
                "customer_id": customer_id,
                "product": values["product"],
                "quantity": quantity,
                "unit_price": unit_price,
                "status": values["status"],
                "total_amount": (unit_price * quantity).quantize(Decimal("0.01")),
            })
        except (ValueError, OverflowError) as exc:
            rejected.append(RejectedRow(source_row, raw_id, str(exc)))

    columns = [
        "order_id", "created_at", "customer_id", "product", "quantity",
        "unit_price", "status", "total_amount",
    ]
    return ValidationResult(pd.DataFrame(accepted, columns=columns), rejected)
