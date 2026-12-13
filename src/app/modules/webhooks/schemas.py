import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.core.enums import MessageEventType


class WebhookEventPayload(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    message_id: uuid.UUID
    event_type: MessageEventType
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebhookProcessResponse(BaseModel):
    status: str
    event_id: str
    message_id: uuid.UUID
    new_message_status: str
    duplicate: bool = False


class WebhookSimulateRequest(BaseModel):
    message_id: uuid.UUID
    event_type: MessageEventType
    event_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
