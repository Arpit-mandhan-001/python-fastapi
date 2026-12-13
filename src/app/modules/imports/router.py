import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.modules.imports.schemas import ImportErrorResponse, ImportJobResponse
from app.modules.imports.service import ImportService

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/customers", response_model=ImportJobResponse, status_code=201)
async def upload_customers_csv(
    file: UploadFile = File(...),
    process_now: bool = Query(default=True),
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> ImportJobResponse:
    """Upload a CSV file to import customers as a tracked job."""
    return await ImportService(db).start_import(file, actor, process_now=process_now)


@router.get("", response_model=list[ImportJobResponse])
async def list_import_jobs(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[ImportJobResponse]:
    """List recent CSV import jobs."""
    return await ImportService(db).list_jobs()


@router.get("/customers/export")
async def export_customers_csv(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> PlainTextResponse:
    """Export active customers as a CSV file."""
    csv_text = await ImportService(db).export_customers_csv()
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=customers.csv"},
    )


@router.get("/{job_id}", response_model=ImportJobResponse)
async def get_import_job(
    job_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> ImportJobResponse:
    """Get status and counts for an import job."""
    return await ImportService(db).get_job(job_id)


@router.get("/{job_id}/errors", response_model=list[ImportErrorResponse])
async def list_import_errors(
    job_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[ImportErrorResponse]:
    """List row-level errors for an import job."""
    return await ImportService(db).list_errors(job_id)


@router.get("/{job_id}/errors/download")
async def download_import_error_report(
    job_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Download the CSV error report for an import job."""
    job = await ImportService(db).get_job(job_id)
    if not job.error_report_path or not Path(job.error_report_path).exists():
        raise NotFoundError(
            "No error report available for this job", code="ERROR_REPORT_NOT_FOUND"
        )
    return FileResponse(
        path=job.error_report_path,
        media_type="text/csv",
        filename=f"import_{job_id}_errors.csv",
    )
