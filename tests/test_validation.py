from decimal import Decimal

import pytest

from orders_etl.validation import load_and_validate_csv


HEADER = "order_id,created_at,customer_id,product,quantity,unit_price,status\n"


def write_csv(tmp_path, contents: str):
    path = tmp_path / "orders.csv"
    path.write_text(contents, encoding="utf-8")
    return path


def test_valid_order_is_normalized_and_total_is_calculated(tmp_path):
    path = write_csv(
        tmp_path,
        HEADER + "101,2026-12-15T10:30:00+03:00,42, Вязаная игрушка ,2,1500.00,paid\n",
    )

    result = load_and_validate_csv(path)

    assert len(result.accepted) == 1
    order = result.accepted.iloc[0]
    assert order["product"] == "Вязаная игрушка"
    assert order["total_amount"] == Decimal("3000.00")
    assert not result.rejected


def test_invalid_row_is_rejected_without_dropping_valid_row(tmp_path):
    path = write_csv(
        tmp_path,
        HEADER
        + "101,2026-12-15T10:30:00+03:00,42,Игрушка,2,100.00,paid\n"
        + "102,2026-12-15T11:00:00+03:00,57,Кружка,0,500.00,shipped\n",
    )

    result = load_and_validate_csv(path)

    assert result.accepted["order_id"].tolist() == [101]
    assert result.rejected[0].source_row == 3
    assert result.rejected[0].order_id == "102"
    assert "quantity" in result.rejected[0].reason


def test_duplicate_order_id_keeps_first_occurrence(tmp_path):
    line = "101,2026-12-15T10:30:00+03:00,42,Игрушка,1,100.00,paid\n"
    result = load_and_validate_csv(write_csv(tmp_path, HEADER + line + line))

    assert len(result.accepted) == 1
    assert "duplicate" in result.rejected[0].reason


def test_missing_required_column_is_batch_error(tmp_path):
    path = write_csv(tmp_path, "order_id,product\n101,Игрушка\n")

    with pytest.raises(ValueError, match="Missing required columns"):
        load_and_validate_csv(path)


def test_empty_file_is_batch_error(tmp_path):
    path = write_csv(tmp_path, "")

    with pytest.raises(ValueError, match="missing or empty"):
        load_and_validate_csv(path)
