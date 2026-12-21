from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.deps import AuthContext
from app.api.periods import close_annual_period


class EmptyPeriodsResult:
    def all(self):
        return []


class CloseGuardSession:
    def __init__(self):
        self.rollback_calls = 0
        self.commit_calls = 0

    def scalars(self, statement):
        return EmptyPeriodsResult()

    def rollback(self):
        self.rollback_calls += 1

    def commit(self):
        self.commit_calls += 1


def make_context(role: str) -> AuthContext:
    return AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role=role,
        email="owner@example.test",
    )


def test_annual_close_rejects_non_admin_before_database_access():
    db = CloseGuardSession()

    with pytest.raises(HTTPException) as exc:
        close_annual_period(2025, make_context("ACCOUNTANT"), db)

    assert exc.value.status_code == 403
    assert db.rollback_calls == 0
    assert db.commit_calls == 0


def test_annual_close_rejects_current_or_future_year():
    db = CloseGuardSession()

    with pytest.raises(HTTPException) as exc:
        close_annual_period(2026, make_context("OWNER"), db)

    assert exc.value.status_code == 409
    assert "después del 31 de diciembre" in exc.value.detail
    assert db.rollback_calls == 0
    assert db.commit_calls == 0


def test_annual_close_missing_periods_rolls_back_without_commit():
    db = CloseGuardSession()

    with pytest.raises(HTTPException) as exc:
        close_annual_period(2025, make_context("OWNER"), db)

    assert exc.value.status_code == 409
    assert "Faltan períodos mensuales" in exc.value.detail
    assert db.rollback_calls == 1
    assert db.commit_calls == 0
