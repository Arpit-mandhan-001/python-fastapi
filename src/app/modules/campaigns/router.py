import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.campaigns.schemas import (
    CampaignCreate,
    CampaignLaunchResponse,
    CampaignResponse,
    CampaignTransitionRequest,
    CampaignUpdate,
)
from app.modules.campaigns.service import CampaignService

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.post("", response_model=CampaignResponse, status_code=201)
async def create_campaign(
    payload: CampaignCreate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    """Create a draft campaign with optional segments and A/B variants."""
    return await CampaignService(db).create_campaign(payload, actor)


@router.get("", response_model=list[CampaignResponse])
async def list_campaigns(
    status: str | None = Query(default=None),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[CampaignResponse]:
    """List campaigns optionally filtered by status."""
    return await CampaignService(db).list_campaigns(status=status)


@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(
    campaign_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    """Get campaign details, segments, and variants."""
    return await CampaignService(db).get_campaign(campaign_id)


@router.patch("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignUpdate,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    """Update a draft/scheduled campaign using optimistic locking."""
    return await CampaignService(db).update_campaign(campaign_id, payload)


@router.post("/{campaign_id}/transition", response_model=CampaignResponse)
async def transition_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignTransitionRequest,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    """Transition a campaign along its allowed state machine."""
    return await CampaignService(db).transition(campaign_id, payload.target_status)


@router.post("/{campaign_id}/launch", response_model=CampaignLaunchResponse)
async def launch_campaign(
    campaign_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignLaunchResponse:
    """Atomically snapshot eligible audience and queue campaign messages."""
    return await CampaignService(db).launch(campaign_id)


@router.post("/{campaign_id}/clone", response_model=CampaignResponse, status_code=201)
async def clone_campaign(
    campaign_id: uuid.UUID,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    """Clone an existing campaign into a new draft."""
    return await CampaignService(db).clone_campaign(campaign_id, actor)
