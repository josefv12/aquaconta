from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, model_validator

class VoucherLineCreate(BaseModel):
    account_id: UUID
    production_cycle_id: UUID | None = None
    memo: str | None = Field(default=None, max_length=500)
    debit: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=18, decimal_places=2)
    credit: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=18, decimal_places=2)

    @model_validator(mode="after")
    def exactly_one_side(self):
        if (self.debit > 0) == (self.credit > 0):
            raise ValueError("Cada línea debe tener débito o crédito, pero no ambos.")
        return self

class VoucherCreate(BaseModel):
    voucher_type: Literal["GENERAL","RECEIPT","PAYMENT","TRANSFER","ADJUSTMENT","REVERSAL","CLOSING"] = "GENERAL"
    accounting_period_id: UUID
    entry_date: date
    description: str = Field(min_length=3, max_length=1000)
    third_party_id: UUID | None = None
    external_reference: str | None = Field(default=None, max_length=120)
    lines: list[VoucherLineCreate] = Field(min_length=2, max_length=100)

    @model_validator(mode="after")
    def balanced_lines(self):
        debit = sum((line.debit for line in self.lines), Decimal("0.00"))
        credit = sum((line.credit for line in self.lines), Decimal("0.00"))
        if debit <= 0 or debit != credit:
            raise ValueError("El comprobante debe estar balanceado: débitos y créditos deben ser iguales y mayores que cero.")
        return self
