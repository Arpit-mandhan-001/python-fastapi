import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import MessageEventType, MessageStatus
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.modules.analytics.schemas import (
    ABWinnerResponse,
    CampaignMetricsResponse,
    CampaignTimeSeriesResponse,
    EngagementScoreResponse,
    TimeSeriesPoint,
    VariantPerformance,
)
from app.modules.campaigns.repository import CampaignRepository
from app.modules.messaging.models import Message, MessageEvent

logger = get_logger(__name__)


def calculate_engagement_score(
    *,
    delivered: int,
    opened: int,
    clicked: int,
    bounced: int,
    unsubscribed: int,
) -> tuple[float, str]:
    """Pure CPU engagement scoring function (0-100) suitable for ProcessPoolExecutor."""
    raw = (delivered * 2.0) + (opened * 10.0) + (clicked * 25.0) - (bounced * 20.0) - (unsubscribed * 50.0)
    score = max(0.0, min(100.0, round(raw, 2)))
    if score >= 70.0:
        tier = "champion"
    elif score >= 35.0:
        tier = "engaged"
    elif score > 0.0:
        tier = "casual"
    else:
        tier = "inactive"
    return score, tier


class AnalyticsService:
    """Aggregates campaign performance, A/B winners, customer engagement, and time series."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.campaign_repo = CampaignRepository(session)

    async def get_campaign_metrics(
        self, campaign_id: uuid.UUID
    ) -> CampaignMetricsResponse:
        campaign = await self.campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise NotFoundError("Campaign not found", code="CAMPAIGN_NOT_FOUND")

        stmt = select(Message).where(Message.campaign_id == campaign_id)
        msgs = list((await self.session.execute(stmt)).scalars().all())

        counts: dict[str, int] = defaultdict(int)
        bounced = 0
        unsubscribed = 0
        for m in msgs:
            counts[m.status] += 1
            if m.bounced:
                bounced += 1
            if m.unsubscribed:
                unsubscribed += 1

        total = len(msgs)
        delivered_plus = (
            counts[MessageStatus.DELIVERED.value]
            + counts[MessageStatus.OPENED.value]
            + counts[MessageStatus.CLICKED.value]
        )
        opened_plus = (
            counts[MessageStatus.OPENED.value] + counts[MessageStatus.CLICKED.value]
        )
        clicked = counts[MessageStatus.CLICKED.value]

        sent_base = max(1, delivered_plus + counts[MessageStatus.SENT.value])
        return CampaignMetricsResponse(
            campaign_id=campaign_id,
            total_messages=total,
            queued=counts[MessageStatus.QUEUED.value],
            sending=counts[MessageStatus.SENDING.value],
            sent=counts[MessageStatus.SENT.value],
            delivered=delivered_plus,
            opened=opened_plus,
            clicked=clicked,
            failed=counts[MessageStatus.FAILED.value],
            dead=counts[MessageStatus.DEAD.value],
            bounced=bounced,
            unsubscribed=unsubscribed,
            delivery_rate=round(delivered_plus / sent_base, 4) if total else 0.0,
            open_rate=round(opened_plus / max(1, delivered_plus), 4) if delivered_plus else 0.0,
            click_rate=round(clicked / max(1, delivered_plus), 4) if delivered_plus else 0.0,
        )

    async def compare_campaigns(
        self, campaign_ids: list[uuid.UUID]
    ) -> list[CampaignMetricsResponse]:
        return [await self.get_campaign_metrics(cid) for cid in campaign_ids]

    async def get_ab_winner(self, campaign_id: uuid.UUID) -> ABWinnerResponse:
        campaign = await self.campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise NotFoundError("Campaign not found", code="CAMPAIGN_NOT_FOUND")

        stmt = select(Message).where(Message.campaign_id == campaign_id)
        msgs = list((await self.session.execute(stmt)).scalars().all())

        by_variant: dict[uuid.UUID, list[Message]] = defaultdict(list)
        for m in msgs:
            if m.variant_id is not None:
                by_variant[m.variant_id].append(m)

        performances: list[VariantPerformance] = []
        for v in campaign.variants:
            v_msgs = by_variant.get(v.id, [])
            sent_cnt = sum(
                1
                for m in v_msgs
                if m.status
                in {
                    MessageStatus.SENT.value,
                    MessageStatus.DELIVERED.value,
                    MessageStatus.OPENED.value,
                    MessageStatus.CLICKED.value,
                }
            )
            opened_cnt = sum(
                1
                for m in v_msgs
                if m.status in {MessageStatus.OPENED.value, MessageStatus.CLICKED.value}
            )
            clicked_cnt = sum(
                1 for m in v_msgs if m.status == MessageStatus.CLICKED.value
            )
            performances.append(
                VariantPerformance(
                    variant_id=v.id,
                    variant_name=v.name,
                    sent_count=sent_cnt,
                    opened_count=opened_cnt,
                    clicked_count=clicked_cnt,
                    open_rate=round(opened_cnt / max(1, sent_cnt), 4) if sent_cnt else 0.0,
                    click_rate=round(clicked_cnt / max(1, sent_cnt), 4) if sent_cnt else 0.0,
                )
            )

        winner = (
            max(performances, key=lambda p: (p.click_rate, p.open_rate, p.sent_count))
            if performances
            else None
        )
        logger.info(
            "ab_winner_computed",
            campaign_id=str(campaign_id),
            winner_variant_id=str(winner.variant_id) if winner else None,
        )
        return ABWinnerResponse(
            campaign_id=campaign_id,
            winner_variant_id=winner.variant_id if winner else None,
            winner_variant_name=winner.variant_name if winner else None,
            variants=performances,
        )

    async def get_customer_engagement_score(
        self, customer_id: uuid.UUID
    ) -> EngagementScoreResponse:
        stmt = (
            select(MessageEvent.type)
            .join(Message, Message.id == MessageEvent.message_id)
            .where(Message.customer_id == customer_id)
        )
        events = list((await self.session.execute(stmt)).scalars().all())
        delivered = sum(1 for e in events if e == MessageEventType.DELIVERED.value)
        opened = sum(1 for e in events if e == MessageEventType.OPENED.value)
        clicked = sum(1 for e in events if e == MessageEventType.CLICKED.value)
        bounced = sum(1 for e in events if e == MessageEventType.BOUNCED.value)
        unsub = sum(1 for e in events if e == MessageEventType.UNSUBSCRIBED.value)

        score, tier = calculate_engagement_score(
            delivered=delivered,
            opened=opened,
            clicked=clicked,
            bounced=bounced,
            unsubscribed=unsub,
        )
        return EngagementScoreResponse(
            customer_id=customer_id,
            score=score,
            tier=tier,
            delivered_count=delivered,
            opened_count=opened,
            clicked_count=clicked,
            bounced_count=bounced,
            unsubscribed_count=unsub,
        )

    async def get_campaign_timeseries(
        self, campaign_id: uuid.UUID
    ) -> CampaignTimeSeriesResponse:
        stmt = (
            select(MessageEvent)
            .join(Message, Message.id == MessageEvent.message_id)
            .where(Message.campaign_id == campaign_id)
            .order_by(MessageEvent.occurred_at.asc())
        )
        events = list((await self.session.execute(stmt)).scalars().all())
        buckets: dict[tuple[str, str], int] = defaultdict(int)
        for ev in events:
            bucket = ev.occurred_at.strftime("%Y-%m-%d %H:00")
            buckets[(bucket, ev.type)] += 1

        points = [
            TimeSeriesPoint(bucket=b, event_type=t, count=c)
            for (b, t), c in sorted(buckets.items())
        ]
        return CampaignTimeSeriesResponse(
            campaign_id=campaign_id,
            points=points,
            generated_at=datetime.now(UTC),
        )
