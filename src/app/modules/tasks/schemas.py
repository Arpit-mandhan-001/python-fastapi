import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import TaskPriority, TaskStatus


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None
    campaign_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    status: str
    priority: str
    due_date: datetime | None
    assignee_id: uuid.UUID | None
    campaign_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class TaskDependencyCreate(BaseModel):
    depends_on_id: uuid.UUID


class TaskCommentCreate(BaseModel):
    body: str = Field(min_length=1)


class TaskCommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    author_id: str
    body: str
    created_at: datetime


class TaskActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    actor_id: str
    action: str
    details: dict[str, Any]
    created_at: datetime


class TaskTemplateItemInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    priority: TaskPriority = TaskPriority.MEDIUM
    relative_due_days: int = 0


class TaskTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    items: list[TaskTemplateItemInput] = Field(min_length=1)


class TaskTemplateItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    priority: str
    relative_due_days: int


class TaskTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    items: list[TaskTemplateItemResponse]
    created_at: datetime


class TaskTemplateInstantiateRequest(BaseModel):
    campaign_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    type: str
    ref_id: str
    day: date
    message: str
    read_at: datetime | None
    created_at: datetime
