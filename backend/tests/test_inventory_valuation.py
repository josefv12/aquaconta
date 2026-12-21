from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.api.integrations_biofloc import biofloc_inventory_valuation


class FakeMappings:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return FakeMappings(self.rows)


class FakeDB:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, *_args, **_kwargs):
        return FakeResult(self.rows)


def movement(source_id, movement_type, quantity, amount, *, unit="kg", product_unit="kg"):
    return {
        "source_id": str(source_id),
        "product_id": "10",
        "product_code": "ALM-10",
        "product_name": "Alimento",
        "product_unit": product_unit,
        "event_date": datetime(2026, 1, source_id, tzinfo=timezone.utc),
        "source_timestamp": None,
        "movement_type_id": str(movement_type),
        "reference_type": None,
        "reference_id": None,
        "quantity": Decimal(str(quantity)) if quantity is not None else None,
        "unit": unit,
        "source_amount": Decimal(str(amount)) if amount is not None else None,
        "source_unit_cost": None,
    }


def value(rows):
    return biofloc_inventory_valuation(
        ctx=SimpleNamespace(business_id="business-test"),
        db=FakeDB(rows),
    )


def test_moving_weighted_average_revalues_issues_and_keeps_inventory_balance():
    result = value([
        movement(1, 1, 10, 100),
        movement(2, 1, 10, 200),
        movement(3, 2, 5, 999),
    ])

    item = result["items"][0]
    assert result["status"] == "VALID"
    assert item["quantity"] == Decimal("15")
    assert item["value"] == Decimal("225")
    assert item["average_unit_cost"] == Decimal("15")
    assert result["totals"]["purchased_value"] == Decimal("300")
    assert result["totals"]["consumed_value"] == Decimal("75")
    assert result["totals"]["on_hand_value"] == Decimal("225")
    assert result["recent_movements"][0]["calculated_amount"] == Decimal("75")


def test_catalog_unit_mismatch_requires_review_and_skips_movement():
    result = value([movement(1, 1, 10, 100, unit="und", product_unit="kg")])

    assert result["status"] == "REQUIRES_REVIEW"
    assert result["items"] == []
    assert "unidad" in result["issues"][0]["reason"].lower()


def test_issue_greater_than_available_stock_requires_review():
    result = value([movement(1, 1, 2, 20), movement(2, 2, 3, 30)])

    assert result["status"] == "REQUIRES_REVIEW"
    assert result["items"][0]["quantity"] == Decimal("2")
    assert any("superior" in issue["reason"].lower() for issue in result["issues"])


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (movement(1, 1, None, 100), "cantidad"),
        (movement(1, 1, 0, 100), "cantidad"),
        (movement(1, 1, 1, None), "costo"),
        (movement(1, 1, 1, 0), "costo"),
        (movement(1, 7, 1, 100), "tipo"),
        (movement(1, 1, 1, 100, product_unit=None), "unidad"),
    ],
)
def test_invalid_movement_fields_require_review(row, reason):
    result = value([row])

    assert result["status"] == "REQUIRES_REVIEW"
    assert any(reason in issue["reason"].lower() for issue in result["issues"])


def test_missing_product_requires_review():
    row = movement(1, 1, 1, 100)
    row["product_name"] = None

    result = value([row])

    assert result["status"] == "REQUIRES_REVIEW"
    assert "catálogo" in result["issues"][0]["reason"].lower()


def test_moving_average_issue_cost_is_rounded_to_currency_precision():
    result = value([
        movement(1, 1, 3, "100.00"),
        movement(2, 2, 1, "1.00"),
    ])
    issue = result["recent_movements"][0]
    assert issue["calculated_amount"] == Decimal("33.33")
    assert result["totals"]["on_hand_value"] == Decimal("66.67")
