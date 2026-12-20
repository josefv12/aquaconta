from decimal import Decimal
from types import SimpleNamespace
from datetime import date
import pytest
from pydantic import ValidationError
from app.api.voucher_reversals import _reversal_lines, VoucherReversalCreate, validate_reversal_date

def test_reversal_lines_swap_debit_and_credit_and_preserve_cycle():
    cycle=SimpleNamespace(value="cycle")
    line=SimpleNamespace(account_id="account",production_cycle_id=cycle,memo="Compra alimento",
                         debit=Decimal("125.00"),credit=Decimal("0.00"))
    result=_reversal_lines([line])[0]
    assert result["account_id"]=="account"
    assert result["production_cycle_id"] is cycle
    assert result["memo"]=="Compra alimento"
    assert result["debit"]==Decimal("0.00")
    assert result["credit"]==Decimal("125.00")

def test_reversal_lines_keep_credit_side_on_debit():
    line=SimpleNamespace(account_id="bank",production_cycle_id=None,memo=None,
                         debit=Decimal("0.00"),credit=Decimal("125.00"))
    result=_reversal_lines([line])[0]
    assert result["debit"]==Decimal("125.00")
    assert result["credit"]==Decimal("0.00")

def test_reversal_reason_validation_preserves_original_text():
    payload=VoucherReversalCreate(entry_date="2026-12-20",reason="  Error de registro  ")
    assert payload.reason=="  Error de registro  "

def test_reversal_reason_rejects_whitespace_only():
    with pytest.raises(ValidationError):
        VoucherReversalCreate(entry_date="2026-12-20",reason="   ")

def test_reversal_date_cannot_precede_original_entry():
    with pytest.raises(ValueError):
        validate_reversal_date(date(2026,12,10),date(2026,12,9))

def test_reversal_date_allows_same_or_later_day():
    validate_reversal_date(date(2026,12,10),date(2026,12,10))
    validate_reversal_date(date(2026,12,10),date(2026,12,11))
