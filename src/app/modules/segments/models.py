from typing import Any

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.mixins import TimestampMixin


class Segment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Saved audience segment defined by a validated rule tree."""

    __tablename__ = "segments"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    rule_tree: Mapped[dict[str, Any]] = mapped_column(nullable=False)
