import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.customers.models import Customer
from app.modules.segments.compiler import compile_rule_tree
from app.modules.segments.models import Segment


class SegmentRepository:
    """Repository for segments and database-side member counting."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, segment_id: uuid.UUID) -> Segment | None:
        stmt = select(Segment).where(Segment.id == segment_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_name(self, name: str) -> Segment | None:
        stmt = select(Segment).where(Segment.name == name)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self) -> list[Segment]:
        stmt = select(Segment).order_by(Segment.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(
        self, *, name: str, description: str | None, rule_tree: dict[str, Any]
    ) -> Segment:
        seg = Segment(name=name, description=description, rule_tree=rule_tree)
        self.session.add(seg)
        await self.session.flush()
        return seg

    async def delete(self, segment: Segment) -> None:
        await self.session.delete(segment)
        await self.session.flush()

    async def count_members(self, rule_tree: dict[str, Any]) -> int:
        expr = compile_rule_tree(rule_tree)
        stmt = select(func.count(Customer.id)).where(
            Customer.deleted_at.is_(None),
            expr,
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_member_ids(
        self, rule_tree: dict[str, Any], limit: int = 100
    ) -> list[uuid.UUID]:
        expr = compile_rule_tree(rule_tree)
        stmt = (
            select(Customer.id)
            .where(Customer.deleted_at.is_(None), expr)
            .order_by(Customer.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())
