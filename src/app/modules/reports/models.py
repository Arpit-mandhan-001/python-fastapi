import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ReportRunStatus
from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.mixins import TimestampMixin


class ReportDefinition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Saved report configuration and optional schedule."""

    __tablename__ = "report_definitions"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    schedule_cron: Mapped[str | None] = mapped_column(String(64), nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ReportRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Execution instance of a report definition."""

    __tablename__ = "report_runs"

    definition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("report_definitions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32), default=ReportRunStatus.PENDING.value, nullable=False, index=True
    )
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
