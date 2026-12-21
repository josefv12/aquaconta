from decimal import Decimal
from datetime import date
from uuid import uuid4
import pytest
from pydantic import ValidationError
from app.api.cash_reconciliations import signed_amount, reconciliation_balances_match, ReconciliationCreate, StatementLineCreate

def test_signed_bank_movement_uses_debit_as_inflow():
    assert signed_amount(Decimal("125000.00"),Decimal("0.00"))==Decimal("125000.00")
    assert signed_amount(Decimal("0.00"),Decimal("25000.00"))==Decimal("-25000.00")

def test_reconciliation_schema_rejects_inverted_date_range():
    with pytest.raises(ValidationError):
        ReconciliationCreate(account_id=uuid4(),period_start=date(2026,12,31),period_end=date(2026,12,1),opening_balance=Decimal("0"),closing_balance=Decimal("0"))

def test_statement_line_rejects_zero_amount():
    with pytest.raises(ValidationError):
        StatementLineCreate(transaction_date=date(2026,12,1),description="Movimiento bancario",amount=Decimal("0.00"))

def test_statement_line_rejects_more_than_two_decimals():
    with pytest.raises(ValidationError):
        StatementLineCreate(transaction_date=date(2026,12,1),description="Movimiento bancario",amount=Decimal("10.001"))


def test_reconciliation_requires_opening_balance_to_match_book_before_period():
    assert not reconciliation_balances_match(
        Decimal("1000.00"), Decimal("200.00"), Decimal("1200.00"),
        Decimal("900.00"), Decimal("1200.00"),
    )


def test_reconciliation_accepts_matching_opening_movements_and_closing_balances():
    assert reconciliation_balances_match(
        Decimal("1000.00"), Decimal("200.00"), Decimal("1200.00"),
        Decimal("1000.00"), Decimal("1200.00"),
    )


def test_reconciliation_rejects_statement_movement_that_does_not_reach_closing_balance():
    assert not reconciliation_balances_match(
        Decimal("1000.00"), Decimal("150.00"), Decimal("1200.00"),
        Decimal("1000.00"), Decimal("1200.00"),
    )
