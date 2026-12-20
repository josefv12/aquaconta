from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.api.deps import AuthContext
from app.api.receivables_payables import third_party_balances


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, _query):
        return FakeResult(self.rows)


def test_receivables_balance_is_debit_less_credit_and_scoped_to_context():
    party_id = uuid4()
    row = SimpleNamespace(
        third_party_id=party_id,
        display_name="Cliente de prueba",
        party_type="CUSTOMER",
        document_type="NIT",
        document_number="900000000",
        debit_total=Decimal("1500000.00"),
        credit_total=Decimal("500000.00"),
        last_activity=date(2026, 12, 18),
    )
    ctx = AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )

    result = third_party_balances("RECEIVABLE", ctx, FakeSession([row]))

    assert result["account_code"] == "1201"
    assert result["total_balance"] == "1000000.00"
    assert result["items"][0]["balance"] == "1000000.00"
    assert result["items"][0]["balance_nature"] == "NORMAL"


def test_payables_balance_is_credit_less_debit():
    row = SimpleNamespace(
        third_party_id=uuid4(),
        display_name="Proveedor de prueba",
        party_type="SUPPLIER",
        document_type="NIT",
        document_number="800000000",
        debit_total=Decimal("200000.00"),
        credit_total=Decimal("900000.00"),
        last_activity=date(2026, 12, 18),
    )
    ctx = AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )

    result = third_party_balances("PAYABLE", ctx, FakeSession([row]))

    assert result["account_code"] == "2101"
    assert result["total_balance"] == "700000.00"
    assert result["items"][0]["balance"] == "700000.00"
