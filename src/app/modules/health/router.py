from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.modules.messaging.repository import MessagingRepository

logger = get_logger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict[str, str]:
    """Liveness probe: confirms the API process is running."""
    return {"status": "ok"}


@router.get("/ready")
async def readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Readiness probe: verifies DB connectivity and at least one recent worker heartbeat."""
    settings = get_settings()
    db_ok = False
    worker_ok = False

    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
        worker_ok = await MessagingRepository(db).has_recent_worker_heartbeat(
            settings.WORKER_HEARTBEAT_TTL_SECONDS
        )
    except Exception as exc:
        logger.error("readiness_db_check_failed", error=str(exc))

    ready = db_ok and worker_ok
    if not ready:
        response.status_code = 503
        logger.warning(
            "readiness_check_not_ready",
            db_ok=db_ok,
            worker_ok=worker_ok,
        )

    return {
        "status": "ready" if ready else "not_ready",
        "checks": {
            "database": "up" if db_ok else "down",
            "worker_heartbeat": "up" if worker_ok else "stale_or_missing",
        },
    }
