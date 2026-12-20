from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, model_validator

class FinancialDocumentCreate(BaseModel):
    kind: Literal["RECEIVABLE","PAYABLE"]
    third_party_id: UUID
    source_voucher_id: UUID
    document_number: str = Field(min_length=1,max_length=120)
    issue_date: date
    due_date: date
    original_amount: Decimal = Field(gt=0,max_digits=18,decimal_places=2)
    @model_validator(mode="after")
    def valid_dates(self):
        if self.due_date < self.issue_date:
            raise ValueError("La fecha de vencimiento no puede ser anterior a la emisión.")
        return self

class PaymentApplicationCreate(BaseModel):
    payment_voucher_id: UUID
    amount: Decimal = Field(gt=0,max_digits=18,decimal_places=2)
    memo: str | None = Field(default=None,max_length=500)
