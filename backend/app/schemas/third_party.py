from pydantic import BaseModel, Field, model_validator
from typing import Literal
from uuid import UUID
from datetime import datetime

PartyType = Literal["CUSTOMER", "SUPPLIER", "EMPLOYEE", "OTHER"]

class ThirdPartyCreate(BaseModel):
    party_type: PartyType
    display_name: str = Field(min_length=2, max_length=180)
    document_type: str | None = Field(default=None, max_length=20)
    document_number: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=1000)

class ThirdPartyOut(BaseModel):
    id: UUID
    party_type: str
    display_name: str
    document_type: str | None
    document_number: str | None
    email: str | None
    phone: str | None
    address: str | None
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


class ThirdPartyUpdate(BaseModel):
    party_type: PartyType | None = None
    display_name: str | None = Field(default=None, min_length=2, max_length=180)
    document_type: str | None = Field(default=None, max_length=20)
    document_number: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Debes indicar al menos un campo para actualizar.")
        return self
