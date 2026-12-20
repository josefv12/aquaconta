from datetime import date
from decimal import Decimal
from app.api.financial_loans import amortization_schedule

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
