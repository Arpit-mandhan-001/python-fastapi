import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.events.bus import event_bus
from app.modules.automation.repository import AutomationRepository
from app.modules.automation.service import AutomationService
from app.modules.messaging.models import Message

logger = get_logger(__name__)


async def handle_customer_created(
    session: AsyncSession, payload: dict[str, Any]
) -> None:
    """Evaluate active automation rules triggered by 'customer.created'."""
    customer_id = uuid.UUID(payload["customer_id"])
    repo = AutomationRepository(session)
    rules = await repo.list_rules(trigger="customer.created")
    for rule in rules:
        action = rule.action or {}
        action_type = action.get("type")
        if action_type == "enroll_sequence" and action.get("sequence_id"):
            seq_id = uuid.UUID(action["sequence_id"])
            await AutomationService(session).enroll_customer(seq_id, customer_id)
        elif action_type == "send_message" and action.get("channel"):
            tv_id = (
                uuid.UUID(action["template_version_id"])
                if action.get("template_version_id")
                else None
            )
            session.add(
                Message(
                    campaign_id=None,
                    customer_id=customer_id,
                    channel=action["channel"],
                    template_version_id=tv_id,
                )
            )
            logger.info(
                "automation_rule_queued_message",
                rule_id=str(rule.id),
                customer_id=str(customer_id),
                channel=action["channel"],
            )


def register_event_handlers() -> None:
    """Subscribe all domain event handlers."""
    event_bus.subscribe("customer.created", handle_customer_created)
