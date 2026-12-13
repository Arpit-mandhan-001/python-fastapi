import uuid
from datetime import datetime

from pydantic import BaseModel


class CampaignMetricsResponse(BaseModel):
    campaign_id: uuid.UUID
    total_messages: int
    queued: int
    sending: int
    sent: int
    delivered: int
    opened: int
    clicked: int
    failed: int
    dead: int
    bounced: int
    unsubscribed: int
    delivery_rate: float
    open_rate: float
    click_rate: float


class VariantPerformance(BaseModel):
    variant_id: uuid.UUID
    variant_name: str
    sent_count: int
    opened_count: int
    clicked_count: int
    open_rate: float
    click_rate: float


class ABWinnerResponse(BaseModel):
    campaign_id: uuid.UUID
    winner_variant_id: uuid.UUID | None
    winner_variant_name: str | None
    variants: list[VariantPerformance]


class EngagementScoreResponse(BaseModel):
    customer_id: uuid.UUID
    score: float
    tier: str
    delivered_count: int
    opened_count: int
    clicked_count: int
    bounced_count: int
    unsubscribed_count: int


class TimeSeriesPoint(BaseModel):
    bucket: str
    event_type: str
    count: int


class CampaignTimeSeriesResponse(BaseModel):
    campaign_id: uuid.UUID
    points: list[TimeSeriesPoint]
    generated_at: datetime
