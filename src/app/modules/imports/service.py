import asyncio
import csv
import io
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import Actor
from app.core.enums import ImportStatus
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.modules.customers.models import Customer
from app.modules.customers.repository import CustomerRepository
from app.modules.imports.repository import ImportRepository
from app.modules.imports.schemas import ImportErrorResponse, ImportJobResponse

logger = get_logger(__name__)


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write_error_csv(path: Path, rows: list[tuple[int, str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["row_number", "field", "message"])
        writer.writerows(rows)


class ImportService:
    """Service for streaming CSV uploads, chunked customer imports, and CSV exports."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ImportRepository(session)
        self.customer_repo = CustomerRepository(session)
        self.settings = get_settings()

    async def start_import(
        self, file: UploadFile, actor: Actor, *, process_now: bool = True
    ) -> ImportJobResponse:
        import_dir = self.settings.STORAGE_DIR / "imports"
        import_dir.mkdir(parents=True, exist_ok=True)
        job_uuid = uuid.uuid4()
        dest = import_dir / f"{job_uuid}.csv"

        content = await file.read()
        await asyncio.to_thread(dest.write_bytes, content)

        job = await self.repo.create_job(file_path=str(dest))
        logger.info(
            "import_job_created",
            job_id=str(job.id),
            actor_id=actor.actor_id,
            bytes=len(content),
        )
        if process_now:
            await self.process_job(job.id)
        return ImportJobResponse.model_validate(job)

    async def process_job(self, job_id: uuid.UUID) -> ImportJobResponse:
        job = await self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Import job not found", code="IMPORT_JOB_NOT_FOUND")

        job.status = ImportStatus.PROCESSING.value
        await self.session.flush()

        path = Path(job.file_path)
        rows = await asyncio.to_thread(_read_csv_rows, path)
        job.total = len(rows)

        error_rows: list[tuple[int, str, str]] = []
        created_count = 0
        error_count = 0

        for idx, row in enumerate(rows, start=1):
            email = (row.get("email") or "").strip().lower()
            if not email or "@" not in email:
                msg = "Invalid or missing email"
                await self.repo.add_error(
                    job_id=job.id, row_number=idx, field="email", message=msg
                )
                error_rows.append((idx, "email", msg))
                error_count += 1
                job.processed = idx
                continue

            existing = await self.customer_repo.get_active_by_email(email)
            if existing is not None:
                msg = "Active customer with email already exists"
                await self.repo.add_error(
                    job_id=job.id, row_number=idx, field="email", message=msg
                )
                error_rows.append((idx, "email", msg))
                error_count += 1
                job.processed = idx
                continue

            tags_raw = row.get("tags") or ""
            tag_names = [t.strip() for t in tags_raw.split(",") if t.strip()]
            tags = await self.customer_repo.get_or_create_tags(tag_names)
            await self.customer_repo.create(
                email=email,
                first_name=(row.get("first_name") or "").strip() or None,
                last_name=(row.get("last_name") or "").strip() or None,
                phone=(row.get("phone") or "").strip() or None,
                attributes={},
                tags=tags,
            )
            created_count += 1
            job.processed = idx

            if idx % 200 == 0:
                await self.session.flush()

        job.created_count = created_count
        job.error_count = error_count
        if error_rows:
            err_path = self.settings.STORAGE_DIR / "imports" / f"{job.id}_errors.csv"
            await asyncio.to_thread(_write_error_csv, err_path, error_rows)
            job.error_report_path = str(err_path)

        job.status = ImportStatus.COMPLETED.value
        await self.session.flush()
        logger.info(
            "import_job_completed",
            job_id=str(job.id),
            total=job.total,
            created_count=created_count,
            error_count=error_count,
        )
        return ImportJobResponse.model_validate(job)

    async def get_job(self, job_id: uuid.UUID) -> ImportJobResponse:
        job = await self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Import job not found", code="IMPORT_JOB_NOT_FOUND")
        return ImportJobResponse.model_validate(job)

    async def list_jobs(self) -> list[ImportJobResponse]:
        return [ImportJobResponse.model_validate(j) for j in await self.repo.list_jobs()]

    async def list_errors(self, job_id: uuid.UUID) -> list[ImportErrorResponse]:
        await self.get_job(job_id)
        errs = await self.repo.list_errors(job_id)
        return [ImportErrorResponse.model_validate(e) for e in errs]

    async def export_customers_csv(self) -> str:
        stmt = (
            select(Customer)
            .where(Customer.deleted_at.is_(None))
            .order_by(Customer.created_at.desc())
            .limit(10000)
        )
        customers = (await self.session.execute(stmt)).scalars().all()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "email", "first_name", "last_name", "phone", "created_at"])
        for c in customers:
            writer.writerow(
                [
                    str(c.id),
                    c.email,
                    c.first_name or "",
                    c.last_name or "",
                    c.phone or "",
                    c.created_at.isoformat(),
                ]
            )
        logger.info("customers_exported_csv", count=len(customers))
        return buf.getvalue()
