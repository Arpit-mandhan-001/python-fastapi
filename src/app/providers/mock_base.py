import asyncio
import random
import uuid

from app.core.logging import get_logger
from app.providers.base import SendRequest, SendResult

logger = get_logger(__name__)


class SeededMockProvider:
    """Deterministic seeded mock provider with configurable latency and failure rates."""

    def __init__(
        self,
        channel: str,
        *,
        seed: int = 42,
        failure_rate: float = 0.05,
        bounce_rate: float = 0.02,
        min_latency_ms: int = 10,
        max_latency_ms: int = 50,
    ) -> None:
        self.channel = channel
        self._rng = random.Random(seed)
        self.failure_rate = failure_rate
        self.bounce_rate = bounce_rate
        self.min_latency_ms = min_latency_ms
        self.max_latency_ms = max_latency_ms
        self._idempotency_cache: dict[str, SendResult] = {}

    async def send(self, request: SendRequest) -> SendResult:
        if request.idempotency_key in self._idempotency_cache:
            logger.info(
                "provider_idempotent_hit",
                channel=self.channel,
                message_id=request.message_id,
                idempotency_key=request.idempotency_key,
            )
            return self._idempotency_cache[request.idempotency_key]

        delay_ms = self._rng.randint(self.min_latency_ms, self.max_latency_ms)
        await asyncio.sleep(delay_ms / 1000.0)

        roll = self._rng.random()
        if roll < self.bounce_rate:
            result = SendResult(
                success=False,
                permanent_error=True,
                error_message=f"Mock {self.channel} hard bounce for {request.recipient}",
            )
        elif roll < self.bounce_rate + self.failure_rate:
            result = SendResult(
                success=False,
                transient_error=True,
                error_message=f"Mock {self.channel} transient 503 timeout",
            )
        else:
            provider_msg_id = f"mock_{self.channel}_{uuid.uuid4().hex[:12]}"
            result = SendResult(
                success=True,
                provider_message_id=provider_msg_id,
            )

        self._idempotency_cache[request.idempotency_key] = result
        logger.info(
            "provider_send_attempted",
            channel=self.channel,
            message_id=request.message_id,
            success=result.success,
            transient_error=result.transient_error,
            permanent_error=result.permanent_error,
            provider_message_id=result.provider_message_id,
        )
        return result
