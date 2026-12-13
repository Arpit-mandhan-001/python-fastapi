import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.modules.segments.compiler import compile_rule_tree
from app.modules.segments.models import Segment
from app.modules.segments.repository import SegmentRepository
from app.modules.segments.schemas import (
    SegmentCountResponse,
    SegmentCreate,
    SegmentResponse,
    SegmentUpdate,
)

logger = get_logger(__name__)


class SegmentService:
    """Business logic for audience segments."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = SegmentRepository(session)

    async def create_segment(self, payload: SegmentCreate) -> SegmentResponse:
        existing = await self.repo.get_by_name(payload.name)
        if existing is not None:
            raise ConflictError("Segment name already exists", code="SEGMENT_CONFLICT")
        rule_dict = payload.rule_tree.model_dump()
        # Validate compilation upfront
        compile_rule_tree(rule_dict)
        seg = await self.repo.create(
            name=payload.name,
            description=payload.description,
            rule_tree=rule_dict,
        )
        logger.info("segment_created", segment_id=str(seg.id), name=seg.name)
        return SegmentResponse.model_validate(seg)

    async def get_segment(self, segment_id: uuid.UUID) -> SegmentResponse:
        seg = await self._require_segment(segment_id)
        return SegmentResponse.model_validate(seg)

    async def list_segments(self) -> list[SegmentResponse]:
        rows = await self.repo.list_all()
        return [SegmentResponse.model_validate(r) for r in rows]

    async def update_segment(
        self, segment_id: uuid.UUID, payload: SegmentUpdate
    ) -> SegmentResponse:
        seg = await self._require_segment(segment_id)
        if payload.name is not None and payload.name != seg.name:
            if await self.repo.get_by_name(payload.name) is not None:
                raise ConflictError("Segment name already exists", code="SEGMENT_CONFLICT")
            seg.name = payload.name
        if payload.description is not None:
            seg.description = payload.description
        if payload.rule_tree is not None:
            rule_dict = payload.rule_tree.model_dump()
            compile_rule_tree(rule_dict)
            seg.rule_tree = rule_dict
        logger.info("segment_updated", segment_id=str(seg.id))
        return SegmentResponse.model_validate(seg)

    async def delete_segment(self, segment_id: uuid.UUID) -> None:
        seg = await self._require_segment(segment_id)
        await self.repo.delete(seg)
        logger.info("segment_deleted", segment_id=str(segment_id))

    async def count_members(self, segment_id: uuid.UUID) -> SegmentCountResponse:
        seg = await self._require_segment(segment_id)
        count = await self.repo.count_members(seg.rule_tree)
        logger.info("segment_members_counted", segment_id=str(seg.id), member_count=count)
        return SegmentCountResponse(segment_id=seg.id, member_count=count)

    async def _require_segment(self, segment_id: uuid.UUID) -> Segment:
        seg = await self.repo.get_by_id(segment_id)
        if seg is None:
            raise NotFoundError("Segment not found", code="SEGMENT_NOT_FOUND")
        return seg
