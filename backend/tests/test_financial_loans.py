from datetime import date
from decimal import Decimal
import pytest
from app.api.financial_loans import amortization_schedule, current_principal_portion

def test_zero_interest_schedule_reconciles_to_principal():
    payment,rows=amortization_schedule(Decimal("1200.00"),Decimal("0.0000"),12,date(2027,1,15))
    assert payment==Decimal("100.00")
    assert sum((r["principal_due"] for r in rows),Decimal("0.00"))==Decimal("1200.00")
    assert all(r["interest_due"]==Decimal("0.00") for r in rows)

def test_interest_schedule_reduces_principal_and_has_final_installment():
    payment,rows=amortization_schedule(Decimal("12000.00"),Decimal("12.0000"),12,date(2027,1,31))
    assert payment>Decimal("1000.00")
    assert rows[-1]["principal_due"]>0
    assert rows[-1]["due_date"]==date(2027,12,31)
    assert sum((r["principal_due"] for r in rows),Decimal("0.00"))==Decimal("12000.00")

from types import SimpleNamespace
from app.api.voucher_reversals import _reversal_lines

def test_reversal_swaps_debits_and_credits_without_changing_accounts():
    original=[
        SimpleNamespace(account_id="cash",production_cycle_id=None,memo="Entrada",debit=Decimal("0.00"),credit=Decimal("50.00")),
        SimpleNamespace(account_id="income",production_cycle_id="cycle-1",memo="Venta",debit=Decimal("50.00"),credit=Decimal("0.00")),
    ]
    reversed_lines=_reversal_lines(original)
    assert reversed_lines[0]["account_id"]=="cash"
    assert reversed_lines[0]["debit"]==Decimal("50.00")
    assert reversed_lines[0]["credit"]==Decimal("0.00")
    assert reversed_lines[1]["account_id"]=="income"
    assert reversed_lines[1]["debit"]==Decimal("0.00")
    assert reversed_lines[1]["credit"]==Decimal("50.00")

def test_annual_effective_rate_is_converted_to_effective_monthly_rate():
    _,rows=amortization_schedule(Decimal("12000.00"),Decimal("12.0000"),12,date(2027,1,1))
    assert rows[0]["interest_due"]==Decimal("113.87")


def test_current_principal_portion_includes_overdue_and_next_twelve_months_only():
    rows = [
        {"due_date": date(2026, 11, 15), "principal_due": Decimal("100.00"), "principal_paid": Decimal("40.00")},
        {"due_date": date(2027, 12, 20), "principal_due": Decimal("200.00"), "principal_paid": Decimal("50.00")},
        {"due_date": date(2028, 1, 1), "principal_due": Decimal("300.00"), "principal_paid": Decimal("0.00")},
    ]
    assert current_principal_portion(rows, date(2026, 12, 20)) == Decimal("210.00")


def test_current_principal_portion_handles_leap_day_cutoff():
    rows = [
        {"due_date": date(2025, 2, 28), "principal_due": Decimal("75.00"), "principal_paid": Decimal("0.00")},
        {"due_date": date(2025, 3, 1), "principal_due": Decimal("90.00"), "principal_paid": Decimal("0.00")},
    ]
    assert current_principal_portion(rows, date(2024, 2, 29)) == Decimal("75.00")


def test_current_principal_portion_never_returns_negative_pending_principal():
    rows = [
        {"due_date": date(2027, 1, 1), "principal_due": Decimal("100.00"), "principal_paid": Decimal("125.00")},
    ]
    assert current_principal_portion(rows, date(2026, 12, 20)) == Decimal("0.00")


def test_voucher_account_movement_uses_net_debit_or_credit():
    from app.api.financial_loans import _account_movement
    assert _account_movement(Decimal("1000.00"), Decimal("200.00"), "DEBIT") == Decimal("800.00")
    assert _account_movement(Decimal("1000.00"), Decimal("200.00"), "CREDIT") == Decimal("-800.00")


def test_voucher_account_movement_rejects_unknown_side():
    from app.api.financial_loans import _account_movement
    with pytest.raises(ValueError):
        _account_movement(Decimal("100.00"), Decimal("0.00"), "BOTH")


def test_pending_reclassification_draft_blocks_a_second_draft_for_same_date():
    from app.api.financial_loans import _reclassification_draft_blocks

    assert _reclassification_draft_blocks("DRAFT")
    assert not _reclassification_draft_blocks("POSTED")
    assert not _reclassification_draft_blocks("REVERSED")
    assert not _reclassification_draft_blocks(None)
