import asyncio
import json
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import ReportRunStatus
from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.db.mixins import utc_now
from app.modules.campaigns.models import Campaign
from app.modules.customers.models import Customer
from app.modules.messaging.models import Message
from app.modules.reports.repository import ReportRepository
from app.modules.reports.schemas import (
    ReportDefinitionCreate,
    ReportDefinitionResponse,
    ReportRunResponse,
)

logger = get_logger(__name__)


def _write_json_file(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


class ReportService:
    """Generates and serves persisted analytics reports."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ReportRepository(session)
        self.settings = get_settings()

    async def create_definition(
        self, payload: ReportDefinitionCreate
    ) -> ReportDefinitionResponse:
        existing = [
            d for d in await self.repo.list_definitions() if d.name == payload.name
        ]
        if existing:
            raise ConflictError("Report definition name already exists", code="REPORT_CONFLICT")
        defn = await self.repo.create_definition(**payload.model_dump())
        logger.info("report_definition_created", definition_id=str(defn.id), name=defn.name)
        return ReportDefinitionResponse.model_validate(defn)

    async def list_definitions(self) -> list[ReportDefinitionResponse]:
        return [
            ReportDefinitionResponse.model_validate(d)
            for d in await self.repo.list_definitions()
        ]

    async def trigger_run(self, definition_id: uuid.UUID) -> ReportRunResponse:
        defn = await self.repo.get_definition(definition_id)
        if defn is None:
            raise NotFoundError(
                "Report definition not found", code="REPORT_DEFINITION_NOT_FOUND"
            )
        run = await self.repo.create_run(definition_id=defn.id)
        run.status = ReportRunStatus.RUNNING.value
        run.started_at = utc_now()
        await self.session.flush()

        try:
            active_customers = (
                await self.session.execute(
                    select(func.count(Customer.id)).where(Customer.deleted_at.is_(None))
                )
            ).scalar_one()
            total_campaigns = (
                await self.session.execute(select(func.count(Campaign.id)))
            ).scalar_one()
            total_messages = (
                await self.session.execute(select(func.count(Message.id)))
            ).scalar_one()

            report_data = {
                "report_name": defn.name,
                "report_type": defn.report_type,
                "generated_at": utc_now().isoformat(),
                "summary": {
                    "active_customers": int(active_customers),
                    "total_campaigns": int(total_campaigns),
                    "total_messages": int(total_messages),
                },
            }
            out_path = self.settings.STORAGE_DIR / "reports" / f"{run.id}.json"
            await asyncio.to_thread(_write_json_file, out_path, report_data)

            run.file_path = str(out_path)
            run.status = ReportRunStatus.COMPLETED.value
            run.completed_at = utc_now()
            logger.info(
                "report_run_completed",
                run_id=str(run.id),
                definition_id=str(defn.id),
                file_path=run.file_path,
            )
        except Exception as exc:
            run.status = ReportRunStatus.FAILED.value
            run.error_message = str(exc)
            run.completed_at = utc_now()
            logger.exception("report_run_failed", run_id=str(run.id), error=str(exc))

        await self.session.flush()
        return ReportRunResponse.model_validate(run)

    async def list_runs(
        self, definition_id: uuid.UUID | None = None
    ) -> list[ReportRunResponse]:
        return [
            ReportRunResponse.model_validate(r)
            for r in await self.repo.list_runs(definition_id=definition_id)
        ]

    async def get_run(self, run_id: uuid.UUID) -> ReportRunResponse:
        run = await self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Report run not found", code="REPORT_RUN_NOT_FOUND")
        return ReportRunResponse.model_validate(run)
