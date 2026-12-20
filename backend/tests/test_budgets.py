from decimal import Decimal
from app.api.budgets import budget_variance

def test_expense_budget_variance_is_favourable_when_under_budget():
    assert budget_variance(Decimal("1000.00"),Decimal("800.00"),"EXPENSE")==Decimal("200.00")

def test_revenue_budget_variance_is_favourable_when_over_budget():
    assert budget_variance(Decimal("1000.00"),Decimal("1200.00"),"REVENUE")==Decimal("200.00")
