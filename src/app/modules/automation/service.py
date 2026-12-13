import uuid
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import SequenceEnrollmentStatus
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.db.mixins import utc_now
from app.modules.automation.repository import AutomationRepository
from app.modules.automation.schemas import (
    AutomationRuleCreate,
    AutomationRuleResponse,
    SequenceCreate,
    SequenceEnrollmentResponse,
    SequenceResponse,
)
from app.modules.messaging.models import Message

logger = get_logger(__name__)


class AutomationService:
    """Service for automation rules, multi-step sequences, and step execution."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AutomationRepository(session)

    async def create_rule(
        self, payload: AutomationRuleCreate
    ) -> AutomationRuleResponse:
        rule = await self.repo.create_rule(
            name=payload.name,
            trigger=payload.trigger,
            conditions=payload.conditions,
            action=payload.action,
            is_active=payload.is_active,
        )
        logger.info("automation_rule_created", rule_id=str(rule.id), trigger=rule.trigger)
        return AutomationRuleResponse.model_validate(rule)

    async def list_rules(self) -> list[AutomationRuleResponse]:
        return [
            AutomationRuleResponse.model_validate(r)
            for r in await self.repo.list_rules()
        ]

    async def create_sequence(self, payload: SequenceCreate) -> SequenceResponse:
        seq = await self.repo.create_sequence(
            name=payload.name,
            channel=payload.channel.value,
            is_active=payload.is_active,
            steps=[s.model_dump() for s in payload.steps],
        )
        logger.info("sequence_created", sequence_id=str(seq.id), steps=len(seq.steps))
        return SequenceResponse.model_validate(seq)

    async def list_sequences(self) -> list[SequenceResponse]:
        return [
            SequenceResponse.model_validate(s)
            for s in await self.repo.list_sequences()
        ]

    async def enroll_customer(
        self, sequence_id: uuid.UUID, customer_id: uuid.UUID
    ) -> SequenceEnrollmentResponse:
        seq = await self.repo.get_sequence(sequence_id)
        if seq is None:
            raise NotFoundError("Sequence not found", code="SEQUENCE_NOT_FOUND")
        first_delay = seq.steps[0].delay_minutes if seq.steps else 0
        enrollment = await self.repo.enroll(
            customer_id=customer_id,
            sequence_id=sequence_id,
            delay_minutes=first_delay,
        )
        logger.info(
            "sequence_customer_enrolled",
            sequence_id=str(sequence_id),
            customer_id=str(customer_id),
            enrollment_id=str(enrollment.id),
        )
        return SequenceEnrollmentResponse.model_validate(enrollment)

    async def list_enrollments(
        self, sequence_id: uuid.UUID
    ) -> list[SequenceEnrollmentResponse]:
        return [
            SequenceEnrollmentResponse.model_validate(e)
            for e in await self.repo.list_enrollments(sequence_id)
        ]

    async def advance_due_enrollments(self) -> int:
        """Advance all due sequence enrollments by one step and queue messages."""
        due = await self.repo.list_due_enrollments()
        advanced = 0
        for enr in due:
            seq = await self.repo.get_sequence(enr.sequence_id)
            if seq is None or not seq.is_active:
                enr.status = SequenceEnrollmentStatus.CANCELLED.value
                continue
            step = next(
                (s for s in seq.steps if s.step_order == enr.current_step), None
            )
            if step is None:
                enr.status = SequenceEnrollmentStatus.COMPLETED.value
                continue

            self.session.add(
                Message(
                    campaign_id=None,
                    customer_id=enr.customer_id,
                    channel=seq.channel,
                    template_version_id=step.template_version_id,
                )
            )
            next_step = next(
                (s for s in seq.steps if s.step_order == enr.current_step + 1), None
            )
            if next_step is None:
                enr.status = SequenceEnrollmentStatus.COMPLETED.value
            else:
                enr.current_step = next_step.step_order
                enr.next_run_at = utc_now() + timedelta(minutes=next_step.delay_minutes)
            advanced += 1
            logger.info(
                "sequence_step_queued",
                enrollment_id=str(enr.id),
                sequence_id=str(seq.id),
                step_order=step.step_order,
                new_status=enr.status,
            )
        await self.session.flush()
        return advanced
