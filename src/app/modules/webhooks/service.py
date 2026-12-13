from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    EVENT_TO_STATUS,
    MESSAGE_STATUS_RANK,
    ConsentStatus,
    MessageEventType,
    MessageStatus,
)
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.modules.customers.repository import CustomerRepository
from app.modules.messaging.repository import MessagingRepository
from app.modules.webhooks.schemas import WebhookEventPayload, WebhookProcessResponse

logger = get_logger(__name__)


class WebhookService:
    """Idempotent webhook event processor with status precedence ranking."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.msg_repo = MessagingRepository(session)
        self.cust_repo = CustomerRepository(session)

    async def process_event(
        self, payload: WebhookEventPayload
    ) -> WebhookProcessResponse:
        msg = await self.msg_repo.get_message(payload.message_id)
        if msg is None:
            raise NotFoundError("Message not found", code="MESSAGE_NOT_FOUND")

        inserted = await self.msg_repo.record_event_idempotent(
            message_id=msg.id,
            event_id=payload.event_id,
            event_type=payload.event_type.value,
            payload=payload.metadata,
        )
        if not inserted:
            logger.info(
                "webhook_duplicate_ignored",
                event_id=payload.event_id,
                message_id=str(msg.id),
            )
            return WebhookProcessResponse(
                status="duplicate_ignored",
                event_id=payload.event_id,
                message_id=msg.id,
                new_message_status=msg.status,
                duplicate=True,
            )

        # Apply status precedence rank so out-of-order events never move backward
        target_status = EVENT_TO_STATUS.get(payload.event_type)
        if target_status is not None:
            current_rank = MESSAGE_STATUS_RANK.get(MessageStatus(msg.status), 0)
            target_rank = MESSAGE_STATUS_RANK.get(target_status, 0)
            if target_rank > current_rank:
                msg.status = target_status.value

        # Terminal flags tracked separately
        if payload.event_type == MessageEventType.BOUNCED:
            msg.bounced = True
            if msg.status == MessageStatus.QUEUED.value:
                msg.status = MessageStatus.FAILED.value
        elif payload.event_type == MessageEventType.UNSUBSCRIBED:
            msg.unsubscribed = True
            await self.cust_repo.upsert_consent(
                customer_id=msg.customer_id,
                channel=msg.channel,
                status=ConsentStatus.OPTED_OUT.value,
                source="webhook_unsubscribe",
            )
        elif payload.event_type == MessageEventType.FAILED:
            if MESSAGE_STATUS_RANK.get(MessageStatus(msg.status), 0) < 3:
                msg.status = MessageStatus.FAILED.value

        await self.session.flush()
        logger.info(
            "webhook_event_processed",
            event_id=payload.event_id,
            event_type=payload.event_type.value,
            message_id=str(msg.id),
            new_status=msg.status,
            bounced=msg.bounced,
            unsubscribed=msg.unsubscribed,
        )
        return WebhookProcessResponse(
            status="processed",
            event_id=payload.event_id,
            message_id=msg.id,
            new_message_status=msg.status,
            duplicate=False,
        )
