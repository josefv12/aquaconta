from pydantic import ValidationError
import pytest

from app.schemas.account import AccountCreate


def test_asset_requires_liquidity_classification():
    with pytest.raises(ValidationError):
        AccountCreate.model_validate({
            "code": "1801",
            "name": "Activo corriente especial",
            "account_type": "ASSET",
            "normal_balance": "D",
        })


def test_asset_can_be_current_and_inventory():
    account = AccountCreate.model_validate({
        "code": "1801",
        "name": "Inventario de empaque",
        "account_type": "ASSET",
        "normal_balance": "D",
        "liquidity_classification": "CURRENT",
        "cash_flow_activity": "OPERATING",
        "is_inventory": True,
    })
    assert account.liquidity_classification == "CURRENT"
    assert account.is_inventory is True


def test_liability_can_be_non_current():
    account = AccountCreate.model_validate({
        "code": "2501",
        "name": "Obligación financiera a largo plazo",
        "account_type": "LIABILITY",
        "normal_balance": "C",
        "liquidity_classification": "NON_CURRENT",
        "cash_flow_activity": "FINANCING",
    })
    assert account.liquidity_classification == "NON_CURRENT"


@pytest.mark.parametrize("account_type", ["EQUITY", "REVENUE", "EXPENSE", "PRODUCTION_COST", "COST_OF_SALES"])
def test_non_balance_sheet_accounts_reject_liquidity_classification(account_type):
    with pytest.raises(ValidationError):
        AccountCreate.model_validate({
            "code": "9901",
            "name": "Cuenta de prueba",
            "account_type": account_type,
            "normal_balance": "C" if account_type in {"EQUITY", "REVENUE"} else "D",
            "liquidity_classification": "CURRENT",
            "cash_flow_activity": "OPERATING",
        })


def test_inventory_must_be_an_asset():
    with pytest.raises(ValidationError):
        AccountCreate.model_validate({
            "code": "2109",
            "name": "Pasivo marcado como inventario",
            "account_type": "LIABILITY",
            "normal_balance": "C",
            "liquidity_classification": "CURRENT",
            "cash_flow_activity": "OPERATING",
            "is_inventory": True,
        })
