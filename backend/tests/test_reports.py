from decimal import Decimal

from app.api.reports import profit_loss_amount


def test_contra_revenue_reduces_revenue():
    assert profit_loss_amount("REVENUE", Decimal("50.00"), Decimal("0.00")) == Decimal("-50.00")


def test_contra_expense_reduces_expenses():
    assert profit_loss_amount("EXPENSE", Decimal("0.00"), Decimal("50.00")) == Decimal("-50.00")


def test_regular_revenue_and_expense_keep_expected_signs():
    assert profit_loss_amount("REVENUE", Decimal("0.00"), Decimal("100.00")) == Decimal("100.00")
    assert profit_loss_amount("PRODUCTION_COST", Decimal("80.00"), Decimal("0.00")) == Decimal("80.00")
