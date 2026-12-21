from types import SimpleNamespace
from uuid import uuid4

from app.api.deps import AuthContext
from app.api.periods import annual_close_readiness


class FakeScalarResult:
    def all(self):
        return []


class FakeExecuteResult:
    def __init__(self, rows=None, one_row=None):
        self.rows = rows or []
        self.one_row = one_row

    def all(self):
        return self.rows

    def one(self):
        return self.one_row


class FakeSession:
    def __init__(self, scalar_values=None):
        self.execute_calls = []
        self.scalar_calls = 0
        self.scalar_values = list(scalar_values or [0, 0])

    def scalars(self, statement):
        return FakeScalarResult()

    def scalar(self, statement):
        value = self.scalar_values[self.scalar_calls]
        self.scalar_calls += 1
        return value

    def execute(self, statement, params=None):
        sql = str(statement)
        self.execute_calls.append(sql)
        if len(self.execute_calls) == 1:
            return FakeExecuteResult(rows=[
                SimpleNamespace(
                    code="3201", name="Resultados acumulados", is_active=True,
                    is_postable=True, account_type="EQUITY", normal_balance="C",
                    id=uuid4(),
                ),
                SimpleNamespace(
                    code="3301", name="Resultado del ejercicio", is_active=True,
                    is_postable=True, account_type="EQUITY", normal_balance="C",
                    id=uuid4(),
                ),
            ])
        if len(self.execute_calls) == 2:
            return FakeExecuteResult(one_row=(0, 0))
        return FakeExecuteResult(rows=[])


def test_annual_close_readiness_returns_required_equity_account_metadata():
    ctx = AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )
    db = FakeSession()

    result = annual_close_readiness(2026, ctx, db)

    assert result["required_equity_accounts"]["3201"] == {
        "name": "Resultados acumulados",
        "active": True,
        "postable": True,
        "account_type": "EQUITY",
        "normal_balance": "C",
    }
    assert result["required_equity_accounts"]["3301"]["account_type"] == "EQUITY"
    assert result["ready"] is False
    assert result["missing_months"] == list(range(1, 13))
    assert "Esta validación es de solo lectura" in result["note"]
    assert len(db.execute_calls) == 3


def test_annual_close_readiness_blocks_existing_draft_closing_voucher():
    ctx = AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )
    db = FakeSession(scalar_values=[0, 1])

    result = annual_close_readiness(2026, ctx, db)

    assert result["existing_closing_voucher"] is True
    assert "Ya existe un comprobante de cierre anual para este ejercicio." in result["blockers"]
