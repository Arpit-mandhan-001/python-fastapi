import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RuleLeaf(BaseModel):
    field: str
    operator: Literal[
        "eq", "ne", "contains", "in", "gt", "lt", "gte", "lte", "has_tag", "is_null"
    ]
    value: Any = None


class RuleGroup(BaseModel):
    op: Literal["AND", "OR"]
    children: list["RuleGroup | RuleLeaf"] = Field(min_length=1)


RuleGroup.model_rebuild()


class SegmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    rule_tree: RuleGroup


class SegmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    rule_tree: RuleGroup | None = None


class SegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    rule_tree: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class SegmentCountResponse(BaseModel):
    segment_id: uuid.UUID
    member_count: int
