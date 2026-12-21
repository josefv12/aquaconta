from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.api.budgets import (
    budget_periods_overlap,
    budget_scopes_overlap,
    budget_variance,
    find_active_budget_conflict,
)


def test_expense_budget_variance_is_favourable_when_under_budget():
    assert budget_variance(Decimal("1000.00"),Decimal("800.00"),"EXPENSE")==Decimal("200.00")


def test_revenue_budget_variance_is_favourable_when_over_budget():
    assert budget_variance(Decimal("1000.00"),Decimal("1200.00"),"REVENUE")==Decimal("200.00")


def test_budget_periods_overlap_inclusive_of_shared_boundary():
    assert budget_periods_overlap(
        date(2026, 1, 1), date(2026, 3, 31),
        date(2026, 3, 31), date(2026, 6, 30),
    )


def test_budget_scopes_overlap_when_either_scope_is_general():
    cycle_a, cycle_b = uuid4(), uuid4()
    assert budget_scopes_overlap(None, cycle_a)
    assert budget_scopes_overlap(cycle_a, None)
    assert not budget_scopes_overlap(cycle_a, cycle_b)
    assert budget_scopes_overlap(cycle_a, cycle_a)


def test_active_budget_conflict_requires_same_account_overlapping_scope_and_dates():
    account_id, other_account_id = uuid4(), uuid4()
    cycle_a, cycle_b = uuid4(), uuid4()
    candidate = [{"account_id": account_id, "production_cycle_id": cycle_a}]
    active = [
        {
            "budget_id": uuid4(),
            "name": "Presupuesto distinto",
            "period_start": date(2026, 1, 1),
            "period_end": date(2026, 12, 31),
            "account_id": account_id,
            "production_cycle_id": cycle_b,
        },
        {
            "budget_id": uuid4(),
            "name": "Presupuesto misma cuenta y ciclo",
            "period_start": date(2026, 6, 1),
            "period_end": date(2027, 5, 31),
            "account_id": account_id,
            "production_cycle_id": cycle_a,
        },
        {
            "budget_id": uuid4(),
            "name": "Presupuesto otra cuenta",
            "period_start": date(2026, 1, 1),
            "period_end": date(2026, 12, 31),
            "account_id": other_account_id,
            "production_cycle_id": cycle_a,
        },
    ]

    conflict = find_active_budget_conflict(
        candidate, active, date(2026, 1, 1), date(2026, 12, 31)
    )

    assert conflict is not None
    assert conflict["name"] == "Presupuesto misma cuenta y ciclo"


def test_general_budget_scope_conflicts_with_cycle_specific_active_budget():
    account_id, cycle_id = uuid4(), uuid4()
    conflict = find_active_budget_conflict(
        [{"account_id": account_id, "production_cycle_id": None}],
        [{
            "budget_id": uuid4(),
            "name": "Presupuesto por ciclo",
            "period_start": date(2026, 1, 1),
            "period_end": date(2026, 12, 31),
            "account_id": account_id,
            "production_cycle_id": cycle_id,
        }],
        date(2026, 1, 1),
        date(2026, 12, 31),
    )
    assert conflict is not None
