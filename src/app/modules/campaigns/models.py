import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import CampaignStatus
from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.mixins import TimestampMixin


class Campaign(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Marketing campaign with state machine and optimistic locking version."""

    __tablename__ = "campaigns"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=CampaignStatus.DRAFT.value, nullable=False, index=True
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    segments: Mapped[list["CampaignSegment"]] = relationship(
        back_populates="campaign",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    variants: Mapped[list["CampaignVariant"]] = relationship(
        back_populates="campaign",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class CampaignSegment(Base):
    """Links a segment to a campaign as include or exclude."""

    __tablename__ = "campaign_segments"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True
    )
    segment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("segments.id", ondelete="CASCADE"), primary_key=True
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)

    campaign: Mapped[Campaign] = relationship(back_populates="segments")


class CampaignVariant(UUIDPrimaryKeyMixin, Base):
    """A/B test variant for a campaign linking to an immutable template version."""

    __tablename__ = "campaign_variants"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(64), default="Control", nullable=False)
    template_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("template_versions.id", ondelete="RESTRICT"), nullable=False
    )
    split_percent: Mapped[int] = mapped_column(Integer, nullable=False)

    campaign: Mapped[Campaign] = relationship(back_populates="variants")


class CampaignAudience(UUIDPrimaryKeyMixin, Base):
    """Frozen audience snapshot taken atomically at campaign launch."""

    __tablename__ = "campaign_audience"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaign_variants.id", ondelete="CASCADE"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "customer_id", name="uq_campaign_audience_campaign_customer"
        ),
    )
