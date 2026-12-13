import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import SequenceEnrollmentStatus
from app.db.mixins import utc_now
from app.modules.automation.models import (
    AutomationRule,
    Sequence,
    SequenceEnrollment,
    SequenceStep,
)


class AutomationRepository:
    """Repository for automation rules, sequences, and enrollments."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_rule(self, **kwargs) -> AutomationRule:
        rule = AutomationRule(**kwargs)
        self.session.add(rule)
        await self.session.flush()
        return rule

    async def list_rules(self, *, trigger: str | None = None) -> list[AutomationRule]:
        stmt = select(AutomationRule).order_by(AutomationRule.created_at.desc())
        if trigger is not None:
            stmt = stmt.where(
                AutomationRule.trigger == trigger, AutomationRule.is_active.is_(True)
            )
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_sequence(
        self, *, name: str, channel: str, is_active: bool, steps: list[dict]
    ) -> Sequence:
        seq = Sequence(name=name, channel=channel, is_active=is_active)
        self.session.add(seq)
        await self.session.flush()
        for s in steps:
            self.session.add(SequenceStep(sequence_id=seq.id, **s))
        await self.session.flush()
        await self.session.refresh(seq, attribute_names=["steps"])
        return seq

    async def get_sequence(self, sequence_id: uuid.UUID) -> Sequence | None:
        stmt = (
            select(Sequence)
            .options(selectinload(Sequence.steps))
            .where(Sequence.id == sequence_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_sequences(self) -> list[Sequence]:
        stmt = select(Sequence).options(selectinload(Sequence.steps))
        return list((await self.session.execute(stmt)).scalars().all())

    async def enroll(
        self, *, customer_id: uuid.UUID, sequence_id: uuid.UUID, delay_minutes: int
    ) -> SequenceEnrollment:
        enrollment = SequenceEnrollment(
            customer_id=customer_id,
            sequence_id=sequence_id,
            current_step=1,
            next_run_at=utc_now() + timedelta(minutes=delay_minutes),
            status=SequenceEnrollmentStatus.ACTIVE.value,
        )
        self.session.add(enrollment)
        await self.session.flush()
        return enrollment

    async def list_due_enrollments(self, limit: int = 100) -> list[SequenceEnrollment]:
        now = utc_now()
        stmt = (
            select(SequenceEnrollment)
            .where(
                SequenceEnrollment.status == SequenceEnrollmentStatus.ACTIVE.value,
                SequenceEnrollment.next_run_at <= now,
            )
            .order_by(SequenceEnrollment.next_run_at.asc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_enrollments(self, sequence_id: uuid.UUID) -> list[SequenceEnrollment]:
        stmt = (
            select(SequenceEnrollment)
            .where(SequenceEnrollment.sequence_id == sequence_id)
            .order_by(SequenceEnrollment.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
