from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.core.pagination import CursorPage
from app.db.session import get_db
from app.modules.audit.schemas import AuditLogResponse
from app.modules.audit.service import AuditService

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=CursorPage[AuditLogResponse])
async def list_audit_logs(
    target_type: str | None = Query(default=None),
    target_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CursorPage[AuditLogResponse]:
    """List append-only audit logs (manager+ only)."""
    service = AuditService(db)
    return await service.list_logs(
        target_type=target_type,
        target_id=target_id,
        limit=limit,
        cursor=cursor,
    )
