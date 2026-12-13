import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.mixins import TimestampMixin, utc_now


class MessageTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Logical message template with channel and current version pointer."""

    __tablename__ = "message_templates"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    versions: Mapped[list["TemplateVersion"]] = relationship(
        back_populates="template",
        order_by="TemplateVersion.version.desc()",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class TemplateVersion(UUIDPrimaryKeyMixin, Base):
    """Immutable snapshot of a message template at a specific version."""

    __tablename__ = "template_versions"

    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("message_templates.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    subject: Mapped[str | None] = mapped_column(String(256), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    variables: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    template: Mapped[MessageTemplate] = relationship(back_populates="versions")

    __table_args__ = (
        UniqueConstraint(
            "template_id", "version", name="uq_template_versions_template_version"
        ),
    )
