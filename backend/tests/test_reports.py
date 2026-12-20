from decimal import Decimal

from app.api.reports import profit_loss_amount


def test_contra_revenue_reduces_revenue():
    assert profit_loss_amount("REVENUE", Decimal("50.00"), Decimal("0.00")) == Decimal("-50.00")


def test_contra_expense_reduces_expenses():
    assert profit_loss_amount("EXPENSE", Decimal("0.00"), Decimal("50.00")) == Decimal("-50.00")


def test_regular_revenue_and_expense_keep_expected_signs():
    assert profit_loss_amount("REVENUE", Decimal("0.00"), Decimal("100.00")) == Decimal("100.00")
    assert profit_loss_amount("PRODUCTION_COST", Decimal("80.00"), Decimal("0.00")) == Decimal("80.00")
from decimal import Decimal

from app.api.reports import balance_sheet_amount


def test_contra_asset_reduces_total_assets():
    assert balance_sheet_amount("ASSET", Decimal("0.00"), Decimal("125.00")) == Decimal("-125.00")


def test_contra_liability_reduces_total_liabilities():
    assert balance_sheet_amount("LIABILITY", Decimal("75.00"), Decimal("0.00")) == Decimal("-75.00")


def test_owner_withdrawals_reduce_equity():
    assert balance_sheet_amount("EQUITY", Decimal("90.00"), Decimal("0.00")) == Decimal("-90.00")


def test_normal_asset_liability_and_equity_balances_are_positive():
    assert balance_sheet_amount("ASSET", Decimal("200.00"), Decimal("0.00")) == Decimal("200.00")
    assert balance_sheet_amount("LIABILITY", Decimal("0.00"), Decimal("300.00")) == Decimal("300.00")
    assert balance_sheet_amount("EQUITY", Decimal("0.00"), Decimal("400.00")) == Decimal("400.00")


from uuid import uuid4

from sqlalchemy.dialects import postgresql

from app.api.reports import income_statement_lines_query


def test_income_statement_query_excludes_annual_closing_vouchers():
    statement = income_statement_lines_query(uuid4())
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "accounting_vouchers.voucher_type !=" in sql
    assert "CLOSING" in statement.compile(
        dialect=postgresql.dialect()
    ).params.values()
