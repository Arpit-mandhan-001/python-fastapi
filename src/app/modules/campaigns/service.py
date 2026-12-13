import uuid

from sqlalchemy import and_, not_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor
from app.core.enums import (
    CAMPAIGN_ALLOWED_TRANSITIONS,
    ActorType,
    CampaignStatus,
    SegmentMode,
)
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.core.logging import get_logger
from app.modules.campaigns.models import Campaign
from app.modules.campaigns.repository import CampaignRepository
from app.modules.campaigns.schemas import (
    CampaignCreate,
    CampaignLaunchResponse,
    CampaignResponse,
    CampaignUpdate,
)
from app.modules.customers.models import Customer
from app.modules.customers.repository import eligible_audience_query
from app.modules.segments.compiler import compile_rule_tree
from app.modules.segments.repository import SegmentRepository
from app.modules.templates.repository import TemplateRepository

logger = get_logger(__name__)


def transition_campaign_status(
    campaign: Campaign, target: CampaignStatus
) -> CampaignStatus:
    """Single authoritative state machine transition function for campaigns."""
    current = CampaignStatus(campaign.status)
    allowed = CAMPAIGN_ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        logger.warning(
            "campaign_illegal_transition",
            campaign_id=str(campaign.id),
            current_status=current.value,
            target_status=target.value,
        )
        raise ConflictError(
            f"Illegal campaign transition from '{current.value}' to '{target.value}'",
            code="ILLEGAL_CAMPAIGN_TRANSITION",
            details={"current": current.value, "target": target.value},
        )
    campaign.status = target.value
    campaign.version += 1
    logger.info(
        "campaign_status_transitioned",
        campaign_id=str(campaign.id),
        from_status=current.value,
        to_status=target.value,
        version=campaign.version,
    )
    return target


class CampaignService:
    """Campaign lifecycle, optimistic locking, cloning, and atomic launch."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CampaignRepository(session)
        self.segment_repo = SegmentRepository(session)
        self.template_repo = TemplateRepository(session)

    async def create_campaign(
        self, payload: CampaignCreate, actor: Actor
    ) -> CampaignResponse:
        owner_id = (
            uuid.UUID(actor.actor_id)
            if actor.actor_type == ActorType.USER
            else None
        )
        campaign = await self.repo.create(
            name=payload.name,
            channel=payload.channel.value,
            scheduled_at=payload.scheduled_at,
            budget=payload.budget,
            owner_id=owner_id,
        )
        if payload.segments:
            for seg in payload.segments:
                if await self.segment_repo.get_by_id(seg.segment_id) is None:
                    raise NotFoundError(
                        f"Segment {seg.segment_id} not found",
                        code="SEGMENT_NOT_FOUND",
                    )
            await self.repo.add_segments(
                campaign.id, [(s.segment_id, s.mode.value) for s in payload.segments]
            )
        if payload.variants:
            for var in payload.variants:
                if await self.template_repo.get_version_by_id(var.template_version_id) is None:
                    raise NotFoundError(
                        f"Template version {var.template_version_id} not found",
                        code="TEMPLATE_VERSION_NOT_FOUND",
                    )
            await self.repo.add_variants(
                campaign.id,
                [(v.name, v.template_version_id, v.split_percent) for v in payload.variants],
            )
        await self.session.refresh(campaign, attribute_names=["segments", "variants"])
        logger.info("campaign_created", campaign_id=str(campaign.id), name=campaign.name)
        return CampaignResponse.model_validate(campaign)

    async def get_campaign(self, campaign_id: uuid.UUID) -> CampaignResponse:
        campaign = await self._require_campaign(campaign_id)
        return CampaignResponse.model_validate(campaign)

    async def list_campaigns(self, *, status: str | None = None) -> list[CampaignResponse]:
        rows = await self.repo.list_all(status=status)
        return [CampaignResponse.model_validate(r) for r in rows]

    async def update_campaign(
        self, campaign_id: uuid.UUID, payload: CampaignUpdate
    ) -> CampaignResponse:
        campaign = await self._require_campaign(campaign_id, for_update=True)
        if campaign.version != payload.version:
            raise ConflictError(
                "Campaign was modified concurrently; refresh and retry",
                code="OPTIMISTIC_LOCK_CONFLICT",
                details={"expected_version": payload.version, "actual_version": campaign.version},
            )
        if campaign.status not in {CampaignStatus.DRAFT.value, CampaignStatus.SCHEDULED.value}:
            raise ConflictError(
                "Only draft or scheduled campaigns can be edited",
                code="CAMPAIGN_NOT_EDITABLE",
            )
        if payload.name is not None:
            campaign.name = payload.name
        if payload.scheduled_at is not None:
            campaign.scheduled_at = payload.scheduled_at
        if payload.budget is not None:
            campaign.budget = payload.budget
        if payload.segments is not None:
            campaign.segments.clear()
            await self.session.flush()
            await self.repo.add_segments(
                campaign.id, [(s.segment_id, s.mode.value) for s in payload.segments]
            )
        if payload.variants is not None:
            campaign.variants.clear()
            await self.session.flush()
            await self.repo.add_variants(
                campaign.id,
                [(v.name, v.template_version_id, v.split_percent) for v in payload.variants],
            )
        campaign.version += 1
        await self.session.flush()
        await self.session.refresh(campaign, attribute_names=["segments", "variants"])
        logger.info("campaign_updated", campaign_id=str(campaign.id), version=campaign.version)
        return CampaignResponse.model_validate(campaign)

    async def transition(
        self, campaign_id: uuid.UUID, target_status: CampaignStatus
    ) -> CampaignResponse:
        campaign = await self._require_campaign(campaign_id, for_update=True)
        transition_campaign_status(campaign, target_status)
        await self.session.flush()
        return CampaignResponse.model_validate(campaign)

    async def launch(self, campaign_id: uuid.UUID) -> CampaignLaunchResponse:
        """Atomically snapshot eligible audience, assign variants, and queue messages."""
        campaign = await self._require_campaign(campaign_id, for_update=True)

        # If draft, transition draft -> scheduled -> running, or scheduled -> running
        if campaign.status == CampaignStatus.DRAFT.value:
            transition_campaign_status(campaign, CampaignStatus.SCHEDULED)
        transition_campaign_status(campaign, CampaignStatus.RUNNING)

        if not campaign.variants:
            raise DomainValidationError(
                "Campaign must have at least one variant before launch",
                code="MISSING_VARIANTS",
            )
        total_split = sum(v.split_percent for v in campaign.variants)
        if total_split != 100:
            raise DomainValidationError(
                f"Campaign variant splits must sum to 100 (got {total_split})",
                code="INVALID_VARIANT_SPLITS",
            )

        eligible_ids = await self._resolve_eligible_customer_ids(campaign)
        assignments: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = []

        # Deterministic weighted round-robin assignment across variants
        buckets: list[tuple[uuid.UUID, uuid.UUID]] = []
        for v in campaign.variants:
            buckets.extend([(v.id, v.template_version_id)] * v.split_percent)

        for idx, cust_id in enumerate(eligible_ids):
            variant_id, tv_id = buckets[idx % 100]
            assignments.append((cust_id, variant_id, tv_id))

        queued_count = await self.repo.insert_audience_and_messages(
            campaign_id=campaign.id,
            channel=campaign.channel,
            assignments=assignments,
        )
        logger.info(
            "campaign_launched",
            campaign_id=str(campaign.id),
            channel=campaign.channel,
            audience_count=len(eligible_ids),
            messages_queued=queued_count,
            version=campaign.version,
        )
        return CampaignLaunchResponse(
            campaign_id=campaign.id,
            status=campaign.status,
            audience_count=len(eligible_ids),
            messages_queued=queued_count,
            version=campaign.version,
        )

    async def clone_campaign(
        self, campaign_id: uuid.UUID, actor: Actor
    ) -> CampaignResponse:
        src = await self._require_campaign(campaign_id)
        owner_id = (
            uuid.UUID(actor.actor_id)
            if actor.actor_type == ActorType.USER
            else src.owner_id
        )
        clone = await self.repo.create(
            name=f"{src.name} (Copy)",
            channel=src.channel,
            scheduled_at=None,
            budget=src.budget,
            owner_id=owner_id,
        )
        if src.segments:
            await self.repo.add_segments(
                clone.id, [(s.segment_id, s.mode) for s in src.segments]
            )
        if src.variants:
            await self.repo.add_variants(
                clone.id,
                [(v.name, v.template_version_id, v.split_percent) for v in src.variants],
            )
        await self.session.refresh(clone, attribute_names=["segments", "variants"])
        logger.info(
            "campaign_cloned",
            source_campaign_id=str(src.id),
            cloned_campaign_id=str(clone.id),
        )
        return CampaignResponse.model_validate(clone)

    async def _resolve_eligible_customer_ids(
        self, campaign: Campaign
    ) -> list[uuid.UUID]:
        base_stmt = eligible_audience_query(campaign.channel)
        include_exprs = []
        exclude_exprs = []

        for cs in campaign.segments:
            seg = await self.segment_repo.get_by_id(cs.segment_id)
            if seg is None:
                continue
            expr = compile_rule_tree(seg.rule_tree)
            if cs.mode == SegmentMode.INCLUDE.value:
                include_exprs.append(expr)
            else:
                exclude_exprs.append(expr)

        conditions = []
        if include_exprs:
            conditions.append(or_(*include_exprs))
        if exclude_exprs:
            conditions.append(not_(or_(*exclude_exprs)))

        if conditions:
            base_stmt = base_stmt.where(and_(*conditions))

        stmt = base_stmt.order_by(Customer.created_at.asc(), Customer.id.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def _require_campaign(
        self, campaign_id: uuid.UUID, *, for_update: bool = False
    ) -> Campaign:
        campaign = await self.repo.get_by_id(campaign_id, for_update=for_update)
        if campaign is None:
            raise NotFoundError("Campaign not found", code="CAMPAIGN_NOT_FOUND")
        return campaign
