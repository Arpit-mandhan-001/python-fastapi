from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.engine import get_session_factory

logger = get_logger(__name__)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding one DB session per request."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception as exc:
            await session.rollback()
            logger.warning(
                "db_session_rollback",
                error_type=type(exc).__name__,
                error=str(exc),
            )
            raise
        finally:
            await session.close()


@asynccontextmanager
async def async_session_scope() -> AsyncIterator[AsyncSession]:
    """Context manager for background workers, scheduler, and scripts."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception as exc:
            await session.rollback()
            logger.warning(
                "worker_db_session_rollback",
                error_type=type(exc).__name__,
                error=str(exc),
            )
            raise
        finally:
            await session.close()
