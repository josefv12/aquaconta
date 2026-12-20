from decimal import Decimal
from uuid import uuid4

import pytest

from app.api.periods import build_annual_closing_lines


def row(code: str, name: str, normal_balance: str, debit: str, credit: str):
    return {
        "account_id": uuid4(),
        "code": code,
        "name": name,
        "normal_balance": normal_balance,
        "debit_total": Decimal(debit),
        "credit_total": Decimal(credit),
    }


def assert_balanced(lines):
    debits = sum((line["debit"] for line in lines), Decimal("0.00"))
    credits = sum((line["credit"] for line in lines), Decimal("0.00"))
    assert debits == credits


def test_annual_close_transfers_profit_and_closes_revenue_and_expense_accounts():
    revenue = row("4101", "Ventas", "C", "0.00", "1000.00")
    expense = row("5101", "Gastos", "D", "600.00", "0.00")
    retained, current = uuid4(), uuid4()

    lines, result = build_annual_closing_lines([revenue, expense], retained, current, 2025)

    assert result == Decimal("400.00")
    assert len(lines) == 5
    assert lines[0]["account_id"] == revenue["account_id"]
    assert lines[0]["debit"] == Decimal("1000.00")
    assert lines[1]["account_id"] == expense["account_id"]
    assert lines[1]["credit"] == Decimal("600.00")
    assert any(line["account_id"] == retained and line["credit"] == Decimal("400.00") for line in lines)
    assert_balanced(lines)


def test_annual_close_transfers_loss_to_accumulated_results():
    revenue = row("4101", "Ventas", "C", "0.00", "500.00")
    expense = row("5101", "Gastos", "D", "800.00", "0.00")
    retained, current = uuid4(), uuid4()

    lines, result = build_annual_closing_lines([revenue, expense], retained, current, 2025)

    assert result == Decimal("-300.00")
    assert any(line["account_id"] == retained and line["debit"] == Decimal("300.00") for line in lines)
    assert_balanced(lines)


def test_annual_close_handles_debit_nature_contra_revenue():
    contra_revenue = row("4199", "Devoluciones", "D", "125.00", "0.00")
    retained, current = uuid4(), uuid4()

    lines, result = build_annual_closing_lines([contra_revenue], retained, current, 2025)

    assert result == Decimal("-125.00")
    contra_line = next(line for line in lines if line["account_id"] == contra_revenue["account_id"])
    assert contra_line["credit"] == Decimal("125.00")
    assert_balanced(lines)


def test_annual_close_with_zero_net_result_still_closes_each_account():
    revenue = row("4101", "Ventas", "C", "0.00", "500.00")
    expense = row("5101", "Gastos", "D", "500.00", "0.00")

    lines, result = build_annual_closing_lines([revenue, expense], uuid4(), uuid4(), 2025)

    assert result == Decimal("0.00")
    assert len(lines) == 2
    assert_balanced(lines)


def test_annual_close_rejects_unbalanced_generated_entry():
    malformed = row("4101", "Ventas", "C", "100.00", "0.00")
    malformed["normal_balance"] = "INVALID"

    with pytest.raises(ValueError, match="no está balanceado"):
        build_annual_closing_lines([malformed], uuid4(), uuid4(), 2025)
