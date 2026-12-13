import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import SequenceEnrollmentStatus
from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.mixins import TimestampMixin, utc_now


class AutomationRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Event-triggered automation rule."""

    __tablename__ = "automation_rules"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    trigger: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    conditions: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    action: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Sequence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Multi-step messaging sequence."""

    __tablename__ = "sequences"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    steps: Mapped[list["SequenceStep"]] = relationship(
        back_populates="sequence",
        order_by="SequenceStep.step_order.asc()",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class SequenceStep(UUIDPrimaryKeyMixin, Base):
    """Individual step within a messaging sequence."""

    __tablename__ = "sequence_steps"

    sequence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sequences.id", ondelete="CASCADE"), nullable=False
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    condition: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    template_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("template_versions.id", ondelete="RESTRICT"), nullable=False
    )

    sequence: Mapped[Sequence] = relationship(back_populates="steps")

    __table_args__ = (
        UniqueConstraint("sequence_id", "step_order", name="uq_sequence_steps_order"),
    )


class SequenceEnrollment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted, resumable progress of a customer through a sequence."""

    __tablename__ = "sequence_enrollments"

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sequences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    current_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    next_run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default=SequenceEnrollmentStatus.ACTIVE.value,
        nullable=False,
        index=True,
    )
