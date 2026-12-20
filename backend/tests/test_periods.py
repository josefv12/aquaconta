import pytest
from decimal import Decimal
from pydantic import ValidationError
from app.api.periods import AccountingPeriodCreate, build_annual_closing_lines


def test_accounting_period_create_accepts_valid_month():
    payload = AccountingPeriodCreate(year=2026, month=12)
    assert payload.year == 2026
    assert payload.month == 12


@pytest.mark.parametrize("year,month", [(1999, 12), (2201, 1), (2026, 0), (2026, 13)])
def test_accounting_period_create_rejects_out_of_range_dates(year, month):
    with pytest.raises(ValidationError):
        AccountingPeriodCreate(year=year, month=month)


def test_annual_closing_lines_transfer_profit_to_retained_earnings():
    retained = "retained"
    current = "current"
    rows = [
        {"account_id": "sales", "code": "4101", "name": "Ventas", "account_type": "REVENUE", "normal_balance": "C", "debit_total": Decimal("0.00"), "credit_total": Decimal("1000.00")},
        {"account_id": "expense", "code": "5101", "name": "Gastos", "account_type": "EXPENSE", "normal_balance": "D", "debit_total": Decimal("600.00"), "credit_total": Decimal("0.00")},
    ]
    lines, result = build_annual_closing_lines(rows, retained, current, 2026)
    assert result == Decimal("400.00")
    assert sum((line["debit"] for line in lines), Decimal("0.00")) == sum((line["credit"] for line in lines), Decimal("0.00"))
    assert any(line["account_id"] == retained and line["credit"] == Decimal("400.00") for line in lines)
    assert sum((line["debit"] - line["credit"] for line in lines if line["account_id"] == current), Decimal("0.00")) == Decimal("0.00")


def test_annual_closing_lines_transfer_loss_to_retained_earnings():
    rows = [
        {"account_id": "sales", "code": "4101", "name": "Ventas", "account_type": "REVENUE", "normal_balance": "C", "debit_total": Decimal("0.00"), "credit_total": Decimal("300.00")},
        {"account_id": "expense", "code": "5101", "name": "Gastos", "account_type": "EXPENSE", "normal_balance": "D", "debit_total": Decimal("500.00"), "credit_total": Decimal("0.00")},
    ]
    lines, result = build_annual_closing_lines(rows, "retained", "current", 2026)
    assert result == Decimal("-200.00")
    assert sum((line["debit"] for line in lines), Decimal("0.00")) == sum((line["credit"] for line in lines), Decimal("0.00"))
    assert any(line["account_id"] == "retained" and line["debit"] == Decimal("200.00") for line in lines)


def test_annual_closing_lines_close_contra_revenue_by_its_normal_balance():
    rows = [
        {"account_id": "returns", "code": "4199", "name": "Devoluciones", "account_type": "REVENUE", "normal_balance": "D", "debit_total": Decimal("50.00"), "credit_total": Decimal("0.00")},
    ]
    lines, result = build_annual_closing_lines(rows, "retained", "current", 2026)
    assert result == Decimal("-50.00")
    assert lines[0]["account_id"] == "returns"
    assert lines[0]["credit"] == Decimal("50.00")
    assert sum((line["debit"] for line in lines), Decimal("0.00")) == sum((line["credit"] for line in lines), Decimal("0.00"))
