import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.campaigns.models import (
    Campaign,
    CampaignAudience,
    CampaignSegment,
    CampaignVariant,
)
from app.modules.messaging.models import Message


class CampaignRepository:
    """Repository for campaigns, segments, variants, audience snapshots, and queued messages."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self, campaign_id: uuid.UUID, *, for_update: bool = False
    ) -> Campaign | None:
        stmt = (
            select(Campaign)
            .options(selectinload(Campaign.segments), selectinload(Campaign.variants))
            .where(Campaign.id == campaign_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self, *, status: str | None = None) -> list[Campaign]:
        stmt = (
            select(Campaign)
            .options(selectinload(Campaign.segments), selectinload(Campaign.variants))
            .order_by(Campaign.created_at.desc())
        )
        if status is not None:
            stmt = stmt.where(Campaign.status == status)
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(
        self,
        *,
        name: str,
        channel: str,
        scheduled_at,
        budget,
        owner_id: uuid.UUID | None,
    ) -> Campaign:
        campaign = Campaign(
            name=name,
            channel=channel,
            scheduled_at=scheduled_at,
            budget=budget,
            owner_id=owner_id,
        )
        self.session.add(campaign)
        await self.session.flush()
        return campaign

    async def add_segments(
        self, campaign_id: uuid.UUID, segments: list[tuple[uuid.UUID, str]]
    ) -> None:
        for seg_id, mode in segments:
            self.session.add(
                CampaignSegment(campaign_id=campaign_id, segment_id=seg_id, mode=mode)
            )
        await self.session.flush()

    async def add_variants(
        self, campaign_id: uuid.UUID, variants: list[tuple[str, uuid.UUID, int]]
    ) -> None:
        for name, tv_id, split in variants:
            self.session.add(
                CampaignVariant(
                    campaign_id=campaign_id,
                    name=name,
                    template_version_id=tv_id,
                    split_percent=split,
                )
            )
        await self.session.flush()

    async def insert_audience_and_messages(
        self,
        *,
        campaign_id: uuid.UUID,
        channel: str,
        assignments: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]],
    ) -> int:
        """Bulk insert frozen CampaignAudience and queued Message rows."""
        for customer_id, variant_id, template_version_id in assignments:
            self.session.add(
                CampaignAudience(
                    campaign_id=campaign_id,
                    customer_id=customer_id,
                    variant_id=variant_id,
                )
            )
            self.session.add(
                Message(
                    campaign_id=campaign_id,
                    customer_id=customer_id,
                    channel=channel,
                    variant_id=variant_id,
                    template_version_id=template_version_id,
                )
            )
        await self.session.flush()
        return len(assignments)
