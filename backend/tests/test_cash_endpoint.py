from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.api.cash import get_cash_accounts
from app.api.deps import AuthContext


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeScalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, accounts, result_sets):
        self.accounts = accounts
        self.result_sets = iter(result_sets)

    def scalars(self, _query):
        return FakeScalars(self.accounts)

    def execute(self, _query):
        return FakeResult(next(self.result_sets))


def test_cash_accounts_returns_posted_balance_and_recent_movements():
    account_id = uuid4()
    line = SimpleNamespace(
        id=uuid4(),
        debit=Decimal("1250.00"),
        credit=Decimal("250.00"),
        memo="Aporte de caja",
    )
    entry = SimpleNamespace(
        entry_date=date(2026, 12, 16),
        description="Aporte inicial",
    )
    voucher = SimpleNamespace(voucher_number=1, voucher_type="GENERAL")
    account = SimpleNamespace(
        id=account_id,
        code="1101",
        name="Caja",
    )
    db = FakeSession(
        accounts=[account],
        result_sets=[
            [(line, entry, voucher, account)],
            [(account_id, Decimal("1500.00"), Decimal("250.00"))],
        ],
    )
    ctx = AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )

    result = get_cash_accounts(ctx, db)

    assert result["currency"] == "COP"
    assert result["total_balance"] == "1250.00"
    assert result["accounts"][0]["balance"] == "1250.00"
    assert result["movements"][0]["amount"] == "1000.00"
    assert result["movements"][0]["voucher_number"] == 1
