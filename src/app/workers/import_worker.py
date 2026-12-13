from sqlalchemy import select

from app.core.enums import ImportStatus
from app.core.logging import get_logger
from app.db.session import async_session_scope
from app.modules.imports.models import ImportJob
from app.modules.imports.service import ImportService

logger = get_logger(__name__)


async def process_pending_imports() -> int:
    """Find pending CSV import jobs and process them."""
    processed_count = 0
    async with async_session_scope() as session:
        stmt = (
            select(ImportJob)
            .where(ImportJob.status == ImportStatus.PENDING.value)
            .order_by(ImportJob.created_at.asc())
            .limit(5)
        )
        jobs = list((await session.execute(stmt)).scalars().all())
        if not jobs:
            return 0
        service = ImportService(session)
        for job in jobs:
            logger.info("import_worker_processing_job", job_id=str(job.id))
            await service.process_job(job.id)
            processed_count += 1
    return processed_count
