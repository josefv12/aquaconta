from decimal import Decimal

import pytest

from app.api.integrations_biofloc import _expense_destination, _validate_allocation_amount


@pytest.mark.parametrize(
    ("cycle_id", "tank_id", "expected"),
    [(None, None, "GENERAL"), (None, "7", "TANK_PENDING"), ("2", "7", "CYCLE")],
)
def test_expense_destination(cycle_id, tank_id, expected):
    assert _expense_destination(cycle_id, tank_id) == expected


def test_allocation_accepts_amount_within_remaining_balance():
    assert _validate_allocation_amount(Decimal("35.50"), Decimal("100"), Decimal("40")) == Decimal("35.50")


@pytest.mark.parametrize(
    ("amount", "original", "allocated"),
    [
        (Decimal("0"), Decimal("100"), Decimal("0")),
        (Decimal("-1"), Decimal("100"), Decimal("0")),
        (Decimal("60"), Decimal("100"), Decimal("50")),
    ],
)
def test_allocation_rejects_invalid_or_excess_amount(amount, original, allocated):
    with pytest.raises(ValueError):
        _validate_allocation_amount(amount, original, allocated)


def test_allocation_allows_exact_remaining_balance():
    assert _validate_allocation_amount(Decimal("60"), Decimal("100"), Decimal("40")) == Decimal("60.00")


@pytest.mark.parametrize(
    ("status", "expected"),
    [("ACTIVO", True), ("activo", True), (" Producción ", False), ("FINALIZADO", False), (None, False), ("", False)],
)
def test_only_active_cycles_can_receive_allocations(status, expected):
    from app.api.integrations_biofloc import _is_active_cycle
    assert _is_active_cycle(status) is expected


def test_biofloc_write_guard_rejects_viewer():
    from uuid import uuid4
    from fastapi import HTTPException
    from app.api.deps import AuthContext
    from app.api.integrations_biofloc import _require_write
    ctx = AuthContext(user_id=uuid4(), business_id=uuid4(), role="VIEWER", email="viewer@example.test")
    with pytest.raises(HTTPException) as exc:
        _require_write(ctx)
    assert exc.value.status_code == 403


@pytest.mark.parametrize("role", ["OWNER", "ADMIN", "ACCOUNTANT"])
def test_biofloc_write_guard_accepts_finance_roles(role):
    from uuid import uuid4
    from app.api.deps import AuthContext
    from app.api.integrations_biofloc import _require_write
    ctx = AuthContext(user_id=uuid4(), business_id=uuid4(), role=role, email="user@example.test")
    _require_write(ctx)


def test_tank_expense_can_only_be_allocated_to_cycle_in_same_tank():
    from app.api.integrations_biofloc import _validate_tank_allocation
    _validate_tank_allocation("12", "12")


def test_tank_expense_rejects_cycle_in_different_tank():
    from app.api.integrations_biofloc import _validate_tank_allocation
    with pytest.raises(ValueError, match="mismo estanque"):
        _validate_tank_allocation("12", "13")


def test_general_expense_can_be_allocated_without_tank_restriction():
    from app.api.integrations_biofloc import _validate_tank_allocation
    _validate_tank_allocation(None, "13")
