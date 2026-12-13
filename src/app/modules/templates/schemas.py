import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import Channel


class TemplateVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    template_id: uuid.UUID
    version: int
    subject: str | None
    body: str
    variables: list[str]
    created_at: datetime


class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    channel: Channel
    subject: str | None = Field(default=None, max_length=256)
    body: str = Field(min_length=1)
    variables: list[str] = Field(default_factory=list)


class TemplateNewVersionRequest(BaseModel):
    subject: str | None = Field(default=None, max_length=256)
    body: str = Field(min_length=1)
    variables: list[str] = Field(default_factory=list)


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    channel: str
    current_version: int
    versions: list[TemplateVersionResponse]
    created_at: datetime
    updated_at: datetime


class TemplatePreviewRequest(BaseModel):
    version: int | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class TemplatePreviewResponse(BaseModel):
    subject: str | None
    body: str
