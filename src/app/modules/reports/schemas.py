import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ReportDefinitionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    report_type: str = Field(default="campaign_summary", max_length=64)
    schedule_cron: str | None = Field(default=None, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class ReportDefinitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    report_type: str
    schedule_cron: str | None
    params: dict[str, Any]
    is_active: bool
    created_at: datetime


class ReportRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    definition_id: uuid.UUID
    status: str
    file_path: str | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
