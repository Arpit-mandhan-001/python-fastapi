import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.analytics.schemas import (
    ABWinnerResponse,
    CampaignMetricsResponse,
    CampaignTimeSeriesResponse,
    EngagementScoreResponse,
)
from app.modules.analytics.service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/campaigns/compare", response_model=list[CampaignMetricsResponse])
async def compare_campaigns(
    campaign_ids: list[uuid.UUID] = Query(...),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[CampaignMetricsResponse]:
    """Compare performance metrics across multiple campaigns."""
    return await AnalyticsService(db).compare_campaigns(campaign_ids)


@router.get("/campaigns/{campaign_id}", response_model=CampaignMetricsResponse)
async def get_campaign_metrics(
    campaign_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignMetricsResponse:
    """Get delivery, open, click, and bounce metrics for a campaign."""
    return await AnalyticsService(db).get_campaign_metrics(campaign_id)


@router.get("/campaigns/{campaign_id}/ab-winner", response_model=ABWinnerResponse)
async def get_ab_winner(
    campaign_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> ABWinnerResponse:
    """Evaluate A/B variant performance and determine the winning variant."""
    return await AnalyticsService(db).get_ab_winner(campaign_id)


@router.get(
    "/campaigns/{campaign_id}/timeseries",
    response_model=CampaignTimeSeriesResponse,
)
async def get_campaign_timeseries(
    campaign_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignTimeSeriesResponse:
    """Get hourly event time series for a campaign."""
    return await AnalyticsService(db).get_campaign_timeseries(campaign_id)


@router.get(
    "/customers/{customer_id}/score",
    response_model=EngagementScoreResponse,
)
async def get_customer_score(
    customer_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> EngagementScoreResponse:
    """Compute engagement score and tier for a customer."""
    return await AnalyticsService(db).get_customer_engagement_score(customer_id)
