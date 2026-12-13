from datetime import timedelta

from fastapi import Depends, Request
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import RateLimitError
from app.core.logging import get_logger
from app.db.mixins import utc_now
from app.db.session import get_db
from app.modules.auth.models import RateLimitHit

logger = get_logger(__name__)


def rate_limit(action: str):
    """FastAPI dependency enforcing a shared-store sliding window rate limit."""

    async def _limiter(
        request: Request,
        db: AsyncSession = Depends(get_db),
    ) -> None:
        settings = get_settings()
        client_ip = request.client.host if request.client else "unknown"
        bucket_key = f"{action}:{client_ip}"
        now = utc_now()
        window_start = now - timedelta(seconds=settings.RATE_LIMIT_WINDOW_SECONDS)

        # Prune expired hits for this bucket and count current window
        await db.execute(
            delete(RateLimitHit).where(
                RateLimitHit.bucket_key == bucket_key,
                RateLimitHit.created_at < window_start,
            )
        )
        count_stmt = select(func.count(RateLimitHit.id)).where(
            RateLimitHit.bucket_key == bucket_key,
            RateLimitHit.created_at >= window_start,
        )
        current_count = (await db.execute(count_stmt)).scalar_one()

        if current_count >= settings.RATE_LIMIT_MAX_REQUESTS:
            logger.warning(
                "rate_limit_exceeded",
                bucket_key=bucket_key,
                count=current_count,
                limit=settings.RATE_LIMIT_MAX_REQUESTS,
            )
            raise RateLimitError(
                "Too many requests; please try again later",
                code="RATE_LIMITED",
                details={"retry_after_seconds": settings.RATE_LIMIT_WINDOW_SECONDS},
            )

        db.add(RateLimitHit(bucket_key=bucket_key, created_at=now))
        await db.flush()

    return _limiter
