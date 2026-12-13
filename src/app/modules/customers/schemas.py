import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.enums import Channel, ConsentStatus


class ConsentInput(BaseModel):
    channel: Channel
    status: ConsentStatus
    source: str = Field(default="api", max_length=64)


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    channel: str
    status: str
    source: str
    updated_at: datetime


class ConsentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    channel: str
    status: str
    source: str
    occurred_at: datetime


class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class CustomerCreate(BaseModel):
    email: EmailStr
    first_name: str | None = Field(default=None, max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    attributes: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    consents: list[ConsentInput] = Field(default_factory=list)


class CustomerUpdate(BaseModel):
    email: EmailStr | None = None
    first_name: str | None = Field(default=None, max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    attributes: dict[str, Any] | None = None
    tags: list[str] | None = None


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    first_name: str | None
    last_name: str | None
    phone: str | None
    attributes: dict[str, Any]
    tags: list[TagResponse]
    consents: list[ConsentResponse]
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
