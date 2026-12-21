from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.deps import AuthContext
from app.api.integrations_biofloc import (biofloc_cycle_financial, cycle_harvest_target_date, has_continuous_budget_coverage, _accounting_cost_per_kg_sold)


class FakeMappings:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row

    def one(self):
        return self.row

    def all(self):
        return self.row


class FakeResult:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return FakeMappings(self.row)


class FakeSession:
    def __init__(self, rows):
        self.rows = list(rows)
        self.statements = []

    def execute(self, statement, params=None):
        self.statements.append((str(statement), params or {}))
        return FakeResult(self.rows.pop(0))


def context():
    return AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )


def test_cycle_financial_returns_accumulated_monthly_and_explicit_missing_projection():
    mirror_id = uuid4()
    db = FakeSession([
        {
            "id": mirror_id,
            "source_cycle_id": "2",
            "cycle_code": "LT-0000-20261014",
            "status": "ACTIVO",
            "stocking_date": date(2026, 10, 14),
            "closing_date": None,
            "estimated_harvest_date": None,
            "today": date(2026, 12, 20),
        },
        {
            "direct_cost": Decimal("1088187.90"),
            "fingerling_cost": Decimal("330000.00"),
            "feed_cost": Decimal("353636.50"),
            "biofloc_input_cost": Decimal("404551.40"),
            "other_direct_cost": Decimal("0.00"),
            "tank_cost_unallocated": Decimal("0.00"),
            "harvested_kg": Decimal("0"),
            "sold_kg": Decimal("0"),
            "cost_per_kg": None,
            "synced_at": None,
        },
        {
            "cost_total": Decimal("12500.00"),
            "cost_of_sales": Decimal("0.00"),
            "production_cost": Decimal("10000.00"),
            "operating_expenses": Decimal("2500.00"),
            "revenue_total": Decimal("0.00"),
            "month_cost": Decimal("2500.00"),
            "month_revenue": Decimal("0.00"),
        },
        {"paid": Decimal("8200.00")},
        {"amount": Decimal("353301.20"), "movements": 17},
        {"amount": Decimal("150.00"), "movements": 2},
        {"amount": Decimal("750.00"), "movements": 3},
        {"amount": Decimal("250.00"), "movements": 1},
        [],
    ])

    result = biofloc_cycle_financial("2", "2026-12", context(), db)

    assert result["cycle"]["cycle_code"] == "LT-0000-20261014"
    assert result["accumulated"]["biofloc_direct_cost"] == Decimal("1088187.90")
    assert result["accumulated"]["accounting_posted_cost"] == Decimal("12500.00")
    assert result["accumulated"]["accounting_cash_paid"] == Decimal("8200.00")
    assert result["monthly"]["biofloc_inventory_consumption"] == Decimal("353301.20")
    assert result["monthly"]["biofloc_issue_movements"] == 17
    assert result["monthly"]["accounting_posted_cost"] == Decimal("2500.00")
    assert result["accumulated"]["allocated_biofloc_expenses"] == Decimal("750.00")
    assert result["accumulated"]["allocated_biofloc_expense_movements"] == 3
    assert result["monthly"]["biofloc_allocated_expenses"] == Decimal("250.00")
    assert result["monthly"]["biofloc_allocated_expense_movements"] == 1
    assert result["projected"]["status"] == "NO_ACTIVE_CYCLE_BUDGET"
    assert result["projected"]["budgets"] == []
    assert result["projected"]["complete_through_harvest"] is False

    accounting_sql = db.statements[2][0]
    assert "v.status IN ('POSTED','REVERSED')" in accounting_sql
    assert "je.entry_date<=CURRENT_DATE" in accounting_sql
    cash_sql = db.statements[3][0]
    assert "a.code IN" in cash_sql
    monthly_sql = db.statements[4][0]
    assert "source_entity='movimientos_inventario'" in monthly_sql
    assert "payload->>'tipo_movimiento_id'='2'" in monthly_sql


def test_cycle_financial_projection_uses_active_cycle_budget_and_remaining_balance():
    mirror_id = uuid4()
    db = FakeSession([
        {
            "id": mirror_id,
            "source_cycle_id": "2",
            "cycle_code": "LT-0000-20261014",
            "status": "ACTIVO",
            "stocking_date": date(2026, 10, 14),
            "closing_date": None,
            "estimated_harvest_date": date(2027, 4, 14),
            "today": date(2026, 12, 20),
        },
        None,
        {
            "cost_total": Decimal("0"),
            "cost_of_sales": Decimal("0"),
            "production_cost": Decimal("0"),
            "operating_expenses": Decimal("0"),
            "revenue_total": Decimal("0"),
            "month_cost": Decimal("0"),
            "month_revenue": Decimal("0"),
        },
        {"paid": Decimal("0")},
        {"amount": Decimal("0"), "movements": 0},
        {"amount": Decimal("0"), "movements": 0},
        {"amount": Decimal("0"), "movements": 0},
        {"amount": Decimal("0"), "movements": 0},
        [{
            "id": uuid4(),
            "name": "Alimentación ciclo",
            "period_start": date(2026, 12, 1),
            "period_end": date(2027, 4, 14),
            "planned_amount": Decimal("1000000.00"),
            "actual_amount": Decimal("200000.00"),
        }],
    ])

    result = biofloc_cycle_financial("2", "2026-12", context(), db)

    assert result["projected"]["status"] == "BUDGET_AVAILABLE"
    assert result["projected"]["active_cycle_budget_remaining"] == Decimal("800000.00")
    assert result["projected"]["budgets"][0]["remaining"] == Decimal("800000.00")
    assert result["cycle"]["estimated_harvest_date"] == "2027-04-14"
    assert result["projected"]["cycle_closing_date"] is None
    assert result["projected"]["harvest_target_date"] == "2027-04-14"
    assert result["projected"]["complete_through_harvest"] is True
    cycle_sql = db.statements[0][0]
    assert "fecha_estimada_cosecha" in cycle_sql
    assert "LEFT JOIN biofloc_source_records" in cycle_sql


def test_cycle_financial_returns_404_for_cycle_outside_business():
    db = FakeSession([None])

    with pytest.raises(HTTPException) as exc:
        biofloc_cycle_financial("999", "2026-12", context(), db)

    assert exc.value.status_code == 404



def test_budget_coverage_is_incomplete_when_there_is_a_gap_before_harvest():
    periods = [
        (date(2026, 12, 1), date(2027, 1, 15)),
        (date(2027, 1, 17), date(2027, 2, 1)),
    ]
    assert not has_continuous_budget_coverage(
        periods, date(2026, 12, 20), date(2027, 2, 1)
    )


def test_budget_coverage_is_incomplete_when_first_budget_starts_in_future():
    periods = [(date(2027, 1, 1), date(2027, 2, 1))]
    assert not has_continuous_budget_coverage(
        periods, date(2026, 12, 20), date(2027, 2, 1)
    )


def test_budget_coverage_requires_a_known_harvest_date():
    periods = [(date(2026, 12, 1), date(2027, 2, 1))]
    assert not has_continuous_budget_coverage(
        periods, date(2026, 12, 20), None
    )



def test_source_estimated_harvest_date_takes_precedence_over_default_target():
    assert cycle_harvest_target_date(
        date(2026, 10, 14), None, date(2027, 4, 14)
    ) == date(2027, 4, 14)


def test_six_calendar_month_target_is_only_a_fallback_without_source_estimate():
    assert cycle_harvest_target_date(
        date(2026, 10, 14), None
    ) == date(2027, 4, 14)


def test_actual_cycle_closing_date_overrides_source_estimated_target():
    assert cycle_harvest_target_date(
        date(2026, 10, 14), date(2027, 1, 31), date(2027, 4, 14)
    ) == date(2027, 1, 31)


def test_budget_ending_at_default_target_does_not_cover_source_harvest_date():
    assert not has_continuous_budget_coverage(
        [(date(2026, 12, 1), date(2027, 3, 3))],
        date(2026, 12, 20),
        cycle_harvest_target_date(date(2026, 10, 14), None, date(2027, 4, 14)),
    )



def test_accounting_cost_per_kg_sold_uses_cost_of_sales_not_all_cycle_costs():
    # Other operating/production costs are deliberately excluded from cost of sales per kg.
    assert _accounting_cost_per_kg_sold(Decimal("400.00"), Decimal("10")) == Decimal("40.00")


def test_accounting_cost_per_kg_sold_is_not_calculable_without_sales_volume():
    assert _accounting_cost_per_kg_sold(Decimal("400.00"), Decimal("0")) is None
