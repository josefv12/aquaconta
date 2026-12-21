from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from app.api.reports import (
    balance_sheet_amount,
    cash_balance_query,
    income_statement_lines_query,
    profit_loss_amount,
)


def test_contra_revenue_reduces_revenue():
    assert profit_loss_amount("REVENUE", Decimal("50.00"), Decimal("0.00")) == Decimal("-50.00")


def test_contra_expense_reduces_expenses():
    assert profit_loss_amount("EXPENSE", Decimal("0.00"), Decimal("50.00")) == Decimal("-50.00")


def test_regular_revenue_and_expense_keep_expected_signs():
    assert profit_loss_amount("REVENUE", Decimal("0.00"), Decimal("100.00")) == Decimal("100.00")
    assert profit_loss_amount("PRODUCTION_COST", Decimal("80.00"), Decimal("0.00")) == Decimal("80.00")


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


def test_income_statement_query_excludes_annual_closing_vouchers():
    statement = income_statement_lines_query(uuid4())
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "accounting_vouchers.voucher_type !=" in str(compiled)
    assert "CLOSING" in compiled.params.values()



def test_cash_balance_query_uses_only_posted_cash_and_bank_accounts_through_cutoff():
    statement = cash_balance_query(uuid4(), date(2026, 11, 30))
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "accounting_vouchers.status" in sql
    assert "chart_of_accounts.code IN" in sql
    assert any("1101" in str(value) for value in compiled.params.values())
    assert any("1102" in str(value) for value in compiled.params.values())
    assert date(2026, 11, 30) in compiled.params.values()
