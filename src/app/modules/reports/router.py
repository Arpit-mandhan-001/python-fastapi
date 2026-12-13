import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.modules.reports.schemas import (
    ReportDefinitionCreate,
    ReportDefinitionResponse,
    ReportRunResponse,
)
from app.modules.reports.service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/definitions", response_model=ReportDefinitionResponse, status_code=201)
async def create_report_definition(
    payload: ReportDefinitionCreate,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> ReportDefinitionResponse:
    return await ReportService(db).create_definition(payload)


@router.get("/definitions", response_model=list[ReportDefinitionResponse])
async def list_report_definitions(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[ReportDefinitionResponse]:
    return await ReportService(db).list_definitions()


@router.post("/definitions/{definition_id}/run", response_model=ReportRunResponse, status_code=201)
async def run_report(
    definition_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> ReportRunResponse:
    return await ReportService(db).trigger_run(definition_id)


@router.get("/runs", response_model=list[ReportRunResponse])
async def list_report_runs(
    definition_id: uuid.UUID | None = Query(default=None),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[ReportRunResponse]:
    return await ReportService(db).list_runs(definition_id=definition_id)


@router.get("/runs/{run_id}/download")
async def download_report_run(
    run_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    run = await ReportService(db).get_run(run_id)
    if not run.file_path or not Path(run.file_path).exists():
        raise NotFoundError("Report file not found", code="REPORT_FILE_NOT_FOUND")
    return FileResponse(
        path=run.file_path,
        media_type="application/json",
        filename=f"report_{run_id}.json",
    )
