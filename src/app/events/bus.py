from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger

logger = get_logger(__name__)

EventHandler = Callable[[AsyncSession, dict[str, Any]], Awaitable[None]]


class DomainEventBus:
    """In-process async domain event bus executed within the caller's DB session."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        if handler not in self._handlers[event_name]:
            self._handlers[event_name].append(handler)
            logger.debug("event_handler_subscribed", event_name=event_name, handler=handler.__name__)

    async def publish(
        self,
        session: AsyncSession,
        event_name: str,
        payload: dict[str, Any],
    ) -> None:
        handlers = self._handlers.get(event_name, [])
        logger.info(
            "domain_event_published",
            event_name=event_name,
            handler_count=len(handlers),
            payload_keys=list(payload.keys()),
        )
        for handler in handlers:
            try:
                await handler(session, payload)
            except Exception as exc:
                logger.exception(
                    "domain_event_handler_failed",
                    event_name=event_name,
                    handler=handler.__name__,
                    error=str(exc),
                )
                raise


event_bus = DomainEventBus()
