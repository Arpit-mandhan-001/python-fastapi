import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import Channel


class AutomationRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    trigger: str = Field(min_length=1, max_length=64)
    conditions: dict[str, Any] = Field(default_factory=dict)
    action: dict[str, Any]
    is_active: bool = True


class AutomationRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    trigger: str
    conditions: dict[str, Any]
    action: dict[str, Any]
    is_active: bool
    created_at: datetime


class SequenceStepInput(BaseModel):
    step_order: int = Field(ge=1)
    delay_minutes: int = Field(default=0, ge=0)
    condition: dict[str, Any] = Field(default_factory=dict)
    template_version_id: uuid.UUID


class SequenceStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_order: int
    delay_minutes: int
    condition: dict[str, Any]
    template_version_id: uuid.UUID


class SequenceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    channel: Channel
    is_active: bool = True
    steps: list[SequenceStepInput] = Field(min_length=1)


class SequenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    channel: str
    is_active: bool
    steps: list[SequenceStepResponse]
    created_at: datetime


class SequenceEnrollRequest(BaseModel):
    customer_id: uuid.UUID


class SequenceEnrollmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    sequence_id: uuid.UUID
    current_step: int
    next_run_at: datetime
    status: str
    created_at: datetime
