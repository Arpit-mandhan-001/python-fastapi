from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.pagination import CursorPage, decode_cursor, encode_cursor
from app.modules.audit.repository import AuditRepository
from app.modules.audit.schemas import AuditLogResponse

logger = get_logger(__name__)


class AuditService:
    """Service for recording and querying append-only audit logs."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = AuditRepository(session)

    async def record(
        self,
        *,
        actor_type: str,
        actor_id: str,
        action: str,
        target_type: str,
        target_id: str,
        changes: dict[str, Any] | None = None,
    ) -> AuditLogResponse:
        entry = await self.repo.create(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            changes=changes or {},
        )
        logger.info(
            "audit_log_recorded",
            audit_id=str(entry.id),
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
        )
        return AuditLogResponse.model_validate(entry)

    async def list_logs(
        self,
        *,
        target_type: str | None = None,
        target_id: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> CursorPage[AuditLogResponse]:
        decoded = decode_cursor(cursor) if cursor else None
        rows = await self.repo.list_logs(
            target_type=target_type,
            target_id=target_id,
            limit=limit,
            cursor=decoded,
        )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = (
            encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None
        )
        logger.info(
            "audit_logs_listed",
            count=len(items),
            has_more=has_more,
            target_type=target_type,
            target_id=target_id,
        )
        return CursorPage(
            items=[AuditLogResponse.model_validate(r) for r in items],
            next_cursor=next_cursor,
            has_more=has_more,
        )
