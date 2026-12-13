import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.imports.models import ImportError, ImportJob


class ImportRepository:
    """Repository for CSV import jobs and row errors."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_job(self, *, file_path: str) -> ImportJob:
        job = ImportJob(file_path=file_path)
        self.session.add(job)
        await self.session.flush()
        return job

    async def get_job(self, job_id: uuid.UUID) -> ImportJob | None:
        stmt = select(ImportJob).where(ImportJob.id == job_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_jobs(self) -> list[ImportJob]:
        stmt = select(ImportJob).order_by(ImportJob.created_at.desc()).limit(100)
        return list((await self.session.execute(stmt)).scalars().all())

    async def add_error(
        self, *, job_id: uuid.UUID, row_number: int, field: str, message: str
    ) -> ImportError:
        err = ImportError(
            job_id=job_id, row_number=row_number, field=field, message=message
        )
        self.session.add(err)
        return err

    async def list_errors(self, job_id: uuid.UUID) -> list[ImportError]:
        stmt = (
            select(ImportError)
            .where(ImportError.job_id == job_id)
            .order_by(ImportError.row_number.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
