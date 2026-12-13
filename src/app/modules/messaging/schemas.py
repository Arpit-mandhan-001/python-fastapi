import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    campaign_id: uuid.UUID | None
    customer_id: uuid.UUID
    channel: str
    variant_id: uuid.UUID | None
    template_version_id: uuid.UUID | None
    status: str
    attempts: int
    next_attempt_at: datetime
    locked_by: str | None
    locked_at: datetime | None
    provider_message_id: str | None
    last_error: str | None
    bounced: bool
    unsubscribed: bool
    created_at: datetime
    updated_at: datetime


class MessageEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    message_id: uuid.UUID
    event_id: str
    type: str
    occurred_at: datetime
    payload: dict[str, Any]


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    payload: dict[str, Any]
    status: str
    run_at: datetime
    attempts: int
    locked_by: str | None
    heartbeat_at: datetime | None
    last_error: str | None
    unique_key: str | None
    created_at: datetime
    updated_at: datetime
