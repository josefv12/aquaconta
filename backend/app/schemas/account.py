from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field

AccountType = Literal["ASSET","LIABILITY","EQUITY","REVENUE","EXPENSE","PRODUCTION_COST","COST_OF_SALES"]

class AccountCreate(BaseModel):
    code: str = Field(min_length=1, max_length=24, pattern=r"^[0-9A-Za-z.-]+$")
    name: str = Field(min_length=2, max_length=160)
    account_type: AccountType
    normal_balance: Literal["D","C"]
    parent_id: UUID | None = None
    is_postable: bool = True

class AccountOut(BaseModel):
    id: UUID
    code: str
    name: str
    account_type: str
    normal_balance: str
    parent_id: UUID | None
    is_postable: bool
    is_active: bool

    model_config = {"from_attributes": True}
