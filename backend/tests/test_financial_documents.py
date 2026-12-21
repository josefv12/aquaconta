from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
import pytest
from pydantic import ValidationError
from app.api.financial_documents import _document_payload, _net_balance
from app.schemas.financial_document import FinancialDocumentCreate, PaymentApplicationCreate

class FakeSession:
    def __init__(self,applied): self.applied=applied
    def scalar(self,_query): return self.applied

def test_document_payload_calculates_overdue_balance():
    doc=SimpleNamespace(id=uuid4(),business_id=uuid4(),kind="RECEIVABLE",third_party_id=uuid4(),source_voucher_id=uuid4(),document_number="FV-100",issue_date=date(2026,12,1),due_date=date(2026,12,10),original_amount=Decimal("1000.00"))
    result=_document_payload(FakeSession(Decimal("400.00")),doc,date(2026,12,19))
    assert result["outstanding_amount"]=="600.00"
    assert result["status"]=="OVERDUE"
    assert result["overdue_days"]==9

def test_document_payload_marks_fully_paid():
    doc=SimpleNamespace(id=uuid4(),business_id=uuid4(),kind="PAYABLE",third_party_id=uuid4(),source_voucher_id=uuid4(),document_number="FC-22",issue_date=date(2026,12,1),due_date=date(2026,12,10),original_amount=Decimal("1000.00"))
    result=_document_payload(FakeSession(Decimal("1000.00")),doc,date(2026,12,19))
    assert result["outstanding_amount"]=="0.00"
    assert result["status"]=="SETTLED"

def test_document_schema_rejects_due_date_before_issue_date():
    with pytest.raises(ValidationError):
        FinancialDocumentCreate(kind="RECEIVABLE",third_party_id=uuid4(),source_voucher_id=uuid4(),document_number="FV-1",issue_date=date(2026,12,10),due_date=date(2026,12,9),original_amount=Decimal("100.00"))

def test_payment_application_requires_positive_amount():
    with pytest.raises(ValidationError):
        PaymentApplicationCreate(payment_voucher_id=uuid4(),amount=Decimal("0.00"))

@pytest.mark.parametrize(
    "kind,for_payment,debit,credit,expected",
    [
        ("RECEIVABLE", False, "1000.00", "0.00", "1000.00"),
        ("RECEIVABLE", True, "0.00", "400.00", "400.00"),
        ("PAYABLE", False, "0.00", "1500.00", "1500.00"),
        ("PAYABLE", True, "600.00", "0.00", "600.00"),
    ],
)
def test_account_balance_direction_for_invoices_and_payments(kind, for_payment, debit, credit, expected):
    assert _net_balance(Decimal(debit), Decimal(credit), kind, for_payment) == Decimal(expected)
