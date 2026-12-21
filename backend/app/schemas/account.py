from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, model_validator

AccountType = Literal["ASSET","LIABILITY","EQUITY","REVENUE","EXPENSE","PRODUCTION_COST","COST_OF_SALES"]
CashFlowActivity = Literal["OPERATING","INVESTING","FINANCING"]

class AccountCreate(BaseModel):
    code: str = Field(min_length=1, max_length=24, pattern=r"^[0-9A-Za-z.-]+$")
    name: str = Field(min_length=2, max_length=160)
    account_type: AccountType
    normal_balance: Literal["D","C"]
    parent_id: UUID | None = None
    liquidity_classification: Literal["CURRENT","NON_CURRENT"] | None = None
    cash_flow_activity: CashFlowActivity
    is_inventory: bool = False
    is_postable: bool = True

    @model_validator(mode="after")
    def validate_liquidity_classification(self):
        if self.account_type in {"ASSET", "LIABILITY"} and self.liquidity_classification is None:
            raise ValueError("Las cuentas de activo y pasivo requieren clasificación corriente o no corriente.")
        if self.account_type not in {"ASSET", "LIABILITY"} and (self.liquidity_classification is not None or self.is_inventory):
            raise ValueError("La clasificación de liquidez y el indicador de inventario solo aplican a activos y pasivos.")
        if self.is_inventory and self.account_type != "ASSET":
            raise ValueError("Solo una cuenta de activo puede marcarse como inventario.")
        return self

class AccountOut(BaseModel):
    id: UUID
    code: str
    name: str
    account_type: str
    normal_balance: str
    parent_id: UUID | None
    liquidity_classification: str | None
    cash_flow_activity: str
    is_inventory: bool
    is_postable: bool
    is_active: bool

    model_config = {"from_attributes": True}


class AccountClassificationUpdate(BaseModel):
    cash_flow_activity: CashFlowActivity | None = None
    liquidity_classification: Literal["CURRENT","NON_CURRENT"] | None = None
    is_inventory: bool | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Indica al menos una propiedad para actualizar.")
        return self
