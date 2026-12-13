import asyncio
import time
import uuid

from app.core.config import get_settings
from app.core.logging import get_logger, worker_id_ctx
from app.db.session import async_session_scope
from app.modules.messaging.repository import MessagingRepository
from app.modules.messaging.service import MessagingService

logger = get_logger(__name__)


class TokenBucket:
    """Async per-channel token bucket rate limiter."""

    def __init__(self, rate_per_sec: float, capacity: float) -> None:
        self.rate = rate_per_sec
        self.capacity = capacity
        self.tokens = capacity
        self.updated_at = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.updated_at
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.updated_at = now
            if self.tokens < 1.0:
                wait_time = (1.0 - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
                self.tokens = 0.0
                self.updated_at = time.monotonic()
            else:
                self.tokens -= 1.0


_channel_buckets: dict[str, TokenBucket] = {
    "email": TokenBucket(rate_per_sec=50.0, capacity=50.0),
    "sms": TokenBucket(rate_per_sec=20.0, capacity=20.0),
    "push": TokenBucket(rate_per_sec=100.0, capacity=100.0),
}


async def run_send_batch(worker_id: str) -> int:
    """Claim one batch of due messages and deliver them with bounded concurrency."""
    settings = get_settings()
    token = worker_id_ctx.set(worker_id)
    try:
        async with async_session_scope() as session:
            repo = MessagingRepository(session)
            await repo.upsert_heartbeat(worker_id=worker_id, worker_type="send_worker")
            claimed = await repo.claim_due_messages(
                worker_id=worker_id, batch_size=settings.WORKER_BATCH_SIZE
            )
            if not claimed:
                return 0

            logger.info("send_worker_claimed_batch", count=len(claimed))
            sem = asyncio.Semaphore(settings.WORKER_MAX_CONCURRENCY)
            service = MessagingService(session)

            async def _deliver_one(msg) -> None:
                async with sem:
                    bucket = _channel_buckets.get(msg.channel)
                    if bucket:
                        await bucket.acquire()
                    await service.deliver_claimed_message(msg)

            await asyncio.gather(*(_deliver_one(m) for m in claimed))
            return len(claimed)
    finally:
        worker_id_ctx.reset(token)


async def run_reaper(worker_id: str) -> int:
    """Reset stale 'sending' messages whose worker crashed mid-batch."""
    settings = get_settings()
    async with async_session_scope() as session:
        repo = MessagingRepository(session)
        reaped = await repo.reap_stale_sending(settings.WORKER_STALE_LOCK_SECONDS)
        if reaped:
            logger.warning("reaper_reset_stale_messages", count=reaped, worker_id=worker_id)
        return reaped


def generate_worker_id() -> str:
    return f"worker-{uuid.uuid4().hex[:8]}"
