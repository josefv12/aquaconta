from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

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
        "quantity": Decimal(str(quantity)),
        "unit": unit,
        "source_amount": Decimal(str(amount)),
        "source_unit_cost": None,
    }


def test_moving_weighted_average_revalues_issues_and_keeps_inventory_balance():
    rows = [
        movement(1, 1, 10, 100),
        movement(2, 1, 10, 200),
        movement(3, 2, 5, 999),
    ]

    result = biofloc_inventory_valuation(
        ctx=SimpleNamespace(business_id="business-test"),
        db=FakeDB(rows),
    )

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
    result = biofloc_inventory_valuation(
        ctx=SimpleNamespace(business_id="business-test"),
        db=FakeDB([movement(1, 1, 10, 100, unit="und", product_unit="kg")]),
    )

    assert result["status"] == "REQUIRES_REVIEW"
    assert result["items"] == []
    assert "unidad" in result["issues"][0]["reason"].lower()


def test_issue_greater_than_available_stock_requires_review():
    rows = [
        movement(1, 1, 2, 20),
        movement(2, 2, 3, 30),
    ]

    result = biofloc_inventory_valuation(
        ctx=SimpleNamespace(business_id="business-test"),
        db=FakeDB(rows),
    )

    assert result["status"] == "REQUIRES_REVIEW"
    assert result["items"][0]["quantity"] == Decimal("2")
    assert any("superior" in issue["reason"].lower() for issue in result["issues"])
