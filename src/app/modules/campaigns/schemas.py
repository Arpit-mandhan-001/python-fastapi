import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import CampaignStatus, Channel, SegmentMode


class CampaignSegmentInput(BaseModel):
    segment_id: uuid.UUID
    mode: SegmentMode = SegmentMode.INCLUDE


class CampaignVariantInput(BaseModel):
    name: str = Field(default="Control", min_length=1, max_length=64)
    template_version_id: uuid.UUID
    split_percent: int = Field(ge=1, le=100)


class CampaignSegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    segment_id: uuid.UUID
    mode: str


class CampaignVariantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    template_version_id: uuid.UUID
    split_percent: int


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    channel: Channel
    scheduled_at: datetime | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    segments: list[CampaignSegmentInput] = Field(default_factory=list)
    variants: list[CampaignVariantInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_variant_splits(self) -> "CampaignCreate":
        if self.variants:
            total = sum(v.split_percent for v in self.variants)
            if total != 100:
                raise ValueError(f"Variant splits must sum to 100 (got {total})")
        return self


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    scheduled_at: datetime | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    version: int = Field(ge=1, description="Expected version for optimistic locking")
    segments: list[CampaignSegmentInput] | None = None
    variants: list[CampaignVariantInput] | None = None

    @model_validator(mode="after")
    def validate_variant_splits(self) -> "CampaignUpdate":
        if self.variants is not None and len(self.variants) > 0:
            total = sum(v.split_percent for v in self.variants)
            if total != 100:
                raise ValueError(f"Variant splits must sum to 100 (got {total})")
        return self


class CampaignTransitionRequest(BaseModel):
    target_status: CampaignStatus


class CampaignResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    channel: str
    status: str
    scheduled_at: datetime | None
    budget: Decimal | None
    owner_id: uuid.UUID | None
    version: int
    segments: list[CampaignSegmentResponse]
    variants: list[CampaignVariantResponse]
    created_at: datetime
    updated_at: datetime


class CampaignLaunchResponse(BaseModel):
    campaign_id: uuid.UUID
    status: str
    audience_count: int
    messages_queued: int
    version: int
