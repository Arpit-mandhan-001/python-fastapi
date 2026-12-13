import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.reports.models import ReportDefinition, ReportRun


class ReportRepository:
    """Repository for report definitions and runs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_definition(self, **kwargs) -> ReportDefinition:
        defn = ReportDefinition(**kwargs)
        self.session.add(defn)
        await self.session.flush()
        return defn

    async def get_definition(self, defn_id: uuid.UUID) -> ReportDefinition | None:
        stmt = select(ReportDefinition).where(ReportDefinition.id == defn_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_definitions(self) -> list[ReportDefinition]:
        stmt = select(ReportDefinition).order_by(ReportDefinition.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_run(self, *, definition_id: uuid.UUID) -> ReportRun:
        run = ReportRun(definition_id=definition_id)
        self.session.add(run)
        await self.session.flush()
        return run

    async def get_run(self, run_id: uuid.UUID) -> ReportRun | None:
        stmt = select(ReportRun).where(ReportRun.id == run_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_runs(self, definition_id: uuid.UUID | None = None) -> list[ReportRun]:
        stmt = select(ReportRun).order_by(ReportRun.created_at.desc()).limit(100)
        if definition_id is not None:
            stmt = stmt.where(ReportRun.definition_id == definition_id)
        return list((await self.session.execute(stmt)).scalars().all())
