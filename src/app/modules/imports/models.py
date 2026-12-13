import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ImportStatus
from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.mixins import TimestampMixin


class ImportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracked CSV import job."""

    __tablename__ = "import_jobs"

    status: Mapped[str] = mapped_column(
        String(32), default=ImportStatus.PENDING.value, nullable=False, index=True
    )
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    error_report_path: Mapped[str | None] = mapped_column(String(512), nullable=True)


class ImportError(UUIDPrimaryKeyMixin, Base):
    """Per-row validation or conflict error recorded during CSV import."""

    __tablename__ = "import_errors"

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    field: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
