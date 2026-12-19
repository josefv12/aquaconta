from decimal import Decimal
import pytest
from pydantic import ValidationError
from app.schemas.voucher import VoucherCreate

ACCOUNT_A = "00000000-0000-0000-0000-000000000001"
ACCOUNT_B = "00000000-0000-0000-0000-000000000002"
PERIOD = "00000000-0000-0000-0000-000000000003"

def test_accepts_balanced_voucher():
    payload = VoucherCreate.model_validate({
        "accounting_period_id": PERIOD,
        "entry_date": "2026-12-15",
        "description": "Compra de alimento pagada",
        "lines": [
            {"account_id": ACCOUNT_A, "debit": "100000.00", "credit": "0.00"},
            {"account_id": ACCOUNT_B, "debit": "0.00", "credit": "100000.00"},
        ],
    })
    assert sum((line.debit for line in payload.lines), Decimal("0")) == sum((line.credit for line in payload.lines), Decimal("0"))

def test_rejects_unbalanced_voucher():
    with pytest.raises(ValidationError):
        VoucherCreate.model_validate({
            "accounting_period_id": PERIOD,
            "entry_date": "2026-12-15",
            "description": "Comprobante descuadrado",
            "lines": [
                {"account_id": ACCOUNT_A, "debit": "100.00"},
                {"account_id": ACCOUNT_B, "credit": "90.00"},
            ],
        })

def test_rejects_line_with_both_debit_and_credit():
    with pytest.raises(ValidationError):
        VoucherCreate.model_validate({
            "accounting_period_id": PERIOD,
            "entry_date": "2026-12-15",
            "description": "Línea inválida",
            "lines": [
                {"account_id": ACCOUNT_A, "debit": "10.00", "credit": "10.00"},
                {"account_id": ACCOUNT_B, "credit": "10.00"},
            ],
        })
