import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.messaging.schemas import JobResponse, MessageResponse
from app.modules.messaging.service import MessagingService

router = APIRouter(tags=["messaging"])


@router.get("/messages", response_model=list[MessageResponse])
async def list_messages(
    campaign_id: uuid.UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[MessageResponse]:
    """List outbound messages with optional campaign and status filters."""
    return await MessagingService(db).list_messages(
        campaign_id=campaign_id, status=status, limit=limit
    )


@router.post("/messages/{message_id}/retry", response_model=MessageResponse)
async def retry_message(
    message_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Manually re-queue a dead-lettered or failed message."""
    return await MessagingService(db).retry_dead_message(message_id)


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(
    status: str | None = Query(default=None),
    job_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[JobResponse]:
    """Inspect background jobs in the generic queue."""
    return await MessagingService(db).list_jobs(
        status=status, job_type=job_type, limit=limit
    )


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> JobResponse:
    """Get details for a single background job."""
    return await MessagingService(db).get_job(job_id)


@router.post("/jobs/{job_id}/retry", response_model=JobResponse)
async def retry_job(
    job_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> JobResponse:
    """Retry a background job."""
    return await MessagingService(db).retry_job(job_id)


@router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
async def cancel_job(
    job_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> JobResponse:
    """Cancel a pending or failed background job."""
    return await MessagingService(db).cancel_job(job_id)
