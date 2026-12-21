from datetime import date
from decimal import Decimal

from app.api.integrations_biofloc import biofloc_cycle_cost_trace


class FakeMappings:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row

    def all(self):
        return self.row

    def one(self):
        return self.row


class FakeResult:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return FakeMappings(self.row)


class FakeSession:
    def __init__(self, rows):
        self.rows = list(rows)

    def execute(self, statement, params=None):
        return FakeResult(self.rows.pop(0))


class FakeContext:
    business_id = "00000000-0000-0000-0000-000000000001"


def test_unlinked_issues_from_other_cycles_do_not_invalidate_this_cycle_trace():
    db = FakeSession([
        {
            "cycle_code": "LT-TEST",
            "direct_cost": Decimal("100.00"),
            "fingerling_cost": Decimal("20.00"),
            "feed_cost": Decimal("80.00"),
            "biofloc_input_cost": Decimal("0.00"),
            "other_direct_cost": Decimal("0.00"),
            "tank_cost_unallocated": Decimal("0.00"),
            "harvested_kg": Decimal("0.00"),
            "sold_kg": Decimal("0.00"),
            "cost_per_kg": None,
            "source_payload": {},
        },
        [{"reference_type": "SIEMBRA", "product_name": "Alevinos",
          "unit": "und", "movement_count": 1, "quantity": Decimal("1"),
          "source_cost": Decimal("20.00")}],
        {"movements": 1, "unlinked_global": 4, "movement_cost": Decimal("20.00")},
    ])

    result = biofloc_cycle_cost_trace("2", FakeContext(), db)

    assert result["reconciliation"]["unlinked_issue_movements_global"] == 4
    assert result["reconciliation"]["difference"] == Decimal("-80.00")
    assert result["reconciliation"]["cycle_trace_complete"] is False


def test_cycle_trace_is_complete_when_cycle_cost_matches_even_if_other_issues_are_unlinked():
    db = FakeSession([
        {
            "cycle_code": "LT-TEST",
            "direct_cost": Decimal("20.00"),
            "fingerling_cost": Decimal("20.00"),
            "feed_cost": Decimal("0.00"),
            "biofloc_input_cost": Decimal("0.00"),
            "other_direct_cost": Decimal("0.00"),
            "tank_cost_unallocated": Decimal("0.00"),
            "harvested_kg": Decimal("0.00"),
            "sold_kg": Decimal("0.00"),
            "cost_per_kg": None,
            "source_payload": {},
        },
        [{"reference_type": "SIEMBRA", "product_name": "Alevinos",
          "unit": "und", "movement_count": 1, "quantity": Decimal("1"),
          "source_cost": Decimal("20.00")}],
        {"movements": 1, "unlinked_global": 4, "movement_cost": Decimal("20.00")},
    ])

    result = biofloc_cycle_cost_trace("2", FakeContext(), db)

    assert result["reconciliation"]["difference"] == Decimal("0.00")
    assert result["reconciliation"]["cycle_trace_complete"] is True
