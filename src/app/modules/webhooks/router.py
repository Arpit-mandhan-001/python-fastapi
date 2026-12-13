import json
import time
import uuid

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.core.errors import UnauthorizedError
from app.core.security import sign_webhook_payload, verify_webhook_signature
from app.db.session import get_db
from app.modules.webhooks.schemas import (
    WebhookEventPayload,
    WebhookProcessResponse,
    WebhookSimulateRequest,
)
from app.modules.webhooks.service import WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/provider", response_model=WebhookProcessResponse)
async def receive_provider_webhook(
    request: Request,
    x_webhook_timestamp: str | None = Header(default=None, alias="X-Webhook-Timestamp"),
    x_webhook_signature: str | None = Header(default=None, alias="X-Webhook-Signature"),
    db: AsyncSession = Depends(get_db),
) -> WebhookProcessResponse:
    """Receive and verify a signed provider webhook event idempotently."""
    if not x_webhook_timestamp or not x_webhook_signature:
        raise UnauthorizedError(
            "Missing webhook signature headers", code="MISSING_WEBHOOK_SIGNATURE"
        )
    raw_body = await request.body()
    verify_webhook_signature(x_webhook_timestamp, raw_body, x_webhook_signature)
    payload = WebhookEventPayload.model_validate(json.loads(raw_body.decode("utf-8")))
    return await WebhookService(db).process_event(payload)


@router.post("/simulate", response_model=WebhookProcessResponse)
async def simulate_provider_webhook(
    payload: WebhookSimulateRequest,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> WebhookProcessResponse:
    """Simulate a signed provider webhook delivery for testing and demos."""
    event_id = payload.event_id or f"sim_{uuid.uuid4().hex}"
    event = WebhookEventPayload(
        event_id=event_id,
        message_id=payload.message_id,
        event_type=payload.event_type,
        metadata=payload.metadata,
    )
    ts = str(int(time.time()))
    raw = event.model_dump_json().encode("utf-8")
    sig = sign_webhook_payload(ts, raw)
    verify_webhook_signature(ts, raw, sig)
    return await WebhookService(db).process_event(event)
