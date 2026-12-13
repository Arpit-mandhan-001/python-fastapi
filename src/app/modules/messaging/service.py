import random
import uuid
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import JobStatus, MessageEventType, MessageStatus
from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.db.mixins import utc_now
from app.modules.customers.repository import CustomerRepository
from app.modules.messaging.models import Message
from app.modules.messaging.repository import MessagingRepository
from app.modules.messaging.schemas import JobResponse, MessageResponse
from app.modules.templates.repository import TemplateRepository
from app.modules.templates.service import render_template_safely
from app.providers.base import SendRequest
from app.providers.registry import provider_registry

logger = get_logger(__name__)


def compute_backoff_seconds(attempts: int) -> float:
    """Exponential backoff with jitter for transient send failures."""
    base = min(300.0, float(2**attempts))
    jitter = random.uniform(0.0, 1.0)
    return base + jitter


class MessagingService:
    """Handles message queue inspection, manual retry, job control, and delivery."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = MessagingRepository(session)
        self.customer_repo = CustomerRepository(session)
        self.template_repo = TemplateRepository(session)
        self.settings = get_settings()

    async def list_messages(
        self,
        *,
        campaign_id: uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[MessageResponse]:
        rows = await self.repo.list_messages(
            campaign_id=campaign_id, status=status, limit=limit
        )
        return [MessageResponse.model_validate(r) for r in rows]

    async def retry_dead_message(self, message_id: uuid.UUID) -> MessageResponse:
        msg = await self.repo.get_message(message_id)
        if msg is None:
            raise NotFoundError("Message not found", code="MESSAGE_NOT_FOUND")
        if msg.status not in {MessageStatus.DEAD.value, MessageStatus.FAILED.value}:
            raise ConflictError(
                "Only dead or failed messages can be manually retried",
                code="MESSAGE_NOT_RETRYABLE",
            )
        msg.status = MessageStatus.QUEUED.value
        msg.attempts = 0
        msg.next_attempt_at = utc_now()
        msg.locked_by = None
        msg.locked_at = None
        msg.last_error = None
        logger.info("message_manual_retry_queued", message_id=str(msg.id))
        return MessageResponse.model_validate(msg)

    async def list_jobs(
        self,
        *,
        status: str | None = None,
        job_type: str | None = None,
        limit: int = 50,
    ) -> list[JobResponse]:
        rows = await self.repo.list_jobs(status=status, job_type=job_type, limit=limit)
        return [JobResponse.model_validate(r) for r in rows]

    async def get_job(self, job_id: uuid.UUID) -> JobResponse:
        job = await self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Job not found", code="JOB_NOT_FOUND")
        return JobResponse.model_validate(job)

    async def retry_job(self, job_id: uuid.UUID) -> JobResponse:
        job = await self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Job not found", code="JOB_NOT_FOUND")
        job.status = JobStatus.PENDING.value
        job.run_at = utc_now()
        job.last_error = None
        logger.info("job_manual_retry_scheduled", job_id=str(job.id), job_type=job.type)
        return JobResponse.model_validate(job)

    async def cancel_job(self, job_id: uuid.UUID) -> JobResponse:
        job = await self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Job not found", code="JOB_NOT_FOUND")
        if job.status in {JobStatus.COMPLETED.value, JobStatus.CANCELLED.value}:
            raise ConflictError(
                f"Cannot cancel job in '{job.status}' status",
                code="JOB_NOT_CANCELLABLE",
            )
        job.status = JobStatus.CANCELLED.value
        logger.info("job_cancelled", job_id=str(job.id), job_type=job.type)
        return JobResponse.model_validate(job)

    async def deliver_claimed_message(self, msg: Message) -> None:
        """Re-check consent, render template, call provider, and update message state."""
        eligible = await self.customer_repo.is_customer_eligible(
            msg.customer_id, msg.channel
        )
        if not eligible:
            msg.status = MessageStatus.FAILED.value
            msg.unsubscribed = True
            msg.locked_by = None
            msg.locked_at = None
            msg.last_error = "Consent revoked or customer deleted before send"
            logger.info(
                "message_blocked_by_consent",
                message_id=str(msg.id),
                customer_id=str(msg.customer_id),
                channel=msg.channel,
            )
            return

        customer = await self.customer_repo.get_active_by_id(msg.customer_id)
        if customer is None:
            msg.status = MessageStatus.FAILED.value
            msg.last_error = "Customer not found"
            return

        recipient = customer.phone if msg.channel == "sms" else customer.email
        recipient = recipient or customer.email
        subject: str | None = None
        body = "Hello!"
        if msg.template_version_id is not None:
            tv = await self.template_repo.get_version_by_id(msg.template_version_id)
            if tv is not None:
                subject, body = render_template_safely(
                    tv.subject,
                    tv.body,
                    {
                        "first_name": customer.first_name or "",
                        "last_name": customer.last_name or "",
                        "email": customer.email,
                        "attributes": customer.attributes or {},
                    },
                )

        provider = provider_registry.get(msg.channel)
        result = await provider.send(
            SendRequest(
                message_id=str(msg.id),
                idempotency_key=f"msg:{msg.id}",
                recipient=recipient,
                subject=subject,
                body=body,
            )
        )

        msg.locked_by = None
        msg.locked_at = None

        if result.success:
            msg.status = MessageStatus.SENT.value
            msg.provider_message_id = result.provider_message_id
            msg.last_error = None
            await self.repo.record_event_idempotent(
                message_id=msg.id,
                event_id=f"send:{msg.id}:{msg.attempts}",
                event_type=MessageEventType.SENT.value,
                payload={"provider_message_id": result.provider_message_id},
            )
            logger.info(
                "message_sent",
                message_id=str(msg.id),
                provider_message_id=result.provider_message_id,
            )
        elif result.permanent_error:
            msg.status = MessageStatus.FAILED.value
            msg.bounced = True
            msg.last_error = result.error_message
            await self.repo.record_event_idempotent(
                message_id=msg.id,
                event_id=f"bounce:{msg.id}:{msg.attempts}",
                event_type=MessageEventType.BOUNCED.value,
                payload={"error": result.error_message},
            )
            logger.warning(
                "message_permanent_failure",
                message_id=str(msg.id),
                error=result.error_message,
            )
        else:
            msg.last_error = result.error_message
            if msg.attempts >= self.settings.WORKER_MAX_ATTEMPTS:
                msg.status = MessageStatus.DEAD.value
                logger.error(
                    "message_dead_lettered",
                    message_id=str(msg.id),
                    attempts=msg.attempts,
                    error=result.error_message,
                )
            else:
                delay = compute_backoff_seconds(msg.attempts)
                msg.status = MessageStatus.QUEUED.value
                msg.next_attempt_at = utc_now() + timedelta(seconds=delay)
                logger.warning(
                    "message_retry_scheduled",
                    message_id=str(msg.id),
                    attempts=msg.attempts,
                    retry_in_seconds=round(delay, 2),
                )
