import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.segments.schemas import (
    SegmentCountResponse,
    SegmentCreate,
    SegmentResponse,
    SegmentUpdate,
)
from app.modules.segments.service import SegmentService

router = APIRouter(prefix="/segments", tags=["segments"])


@router.post("", response_model=SegmentResponse, status_code=201)
async def create_segment(
    payload: SegmentCreate,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> SegmentResponse:
    """Create a dynamic customer segment."""
    return await SegmentService(db).create_segment(payload)


@router.get("", response_model=list[SegmentResponse])
async def list_segments(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[SegmentResponse]:
    """List all segments."""
    return await SegmentService(db).list_segments()


@router.get("/{segment_id}", response_model=SegmentResponse)
async def get_segment(
    segment_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> SegmentResponse:
    """Get segment details."""
    return await SegmentService(db).get_segment(segment_id)


@router.patch("/{segment_id}", response_model=SegmentResponse)
async def update_segment(
    segment_id: uuid.UUID,
    payload: SegmentUpdate,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> SegmentResponse:
    """Update a segment's metadata or rule tree."""
    return await SegmentService(db).update_segment(segment_id, payload)


@router.delete("/{segment_id}", status_code=204)
async def delete_segment(
    segment_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a segment."""
    await SegmentService(db).delete_segment(segment_id)


@router.get("/{segment_id}/count", response_model=SegmentCountResponse)
async def count_segment_members(
    segment_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> SegmentCountResponse:
    """Compute live database member count for a segment."""
    return await SegmentService(db).count_members(segment_id)
