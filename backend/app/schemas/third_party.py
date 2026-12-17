from pydantic import BaseModel, Field, EmailStr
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
