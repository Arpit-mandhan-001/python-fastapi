import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, get_current_actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.tasks.schemas import (
    NotificationResponse,
    TaskActivityResponse,
    TaskCommentCreate,
    TaskCommentResponse,
    TaskCreate,
    TaskDependencyCreate,
    TaskResponse,
    TaskTemplateCreate,
    TaskTemplateInstantiateRequest,
    TaskTemplateResponse,
    TaskUpdate,
)
from app.modules.tasks.service import TaskService

router = APIRouter(tags=["tasks"])


@router.post("/tasks", response_model=TaskResponse, status_code=201)
async def create_task(
    payload: TaskCreate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    return await TaskService(db).create_task(payload, actor)


@router.get("/tasks", response_model=list[TaskResponse])
async def list_tasks(
    status: str | None = Query(default=None),
    campaign_id: uuid.UUID | None = Query(default=None),
    assignee_id: uuid.UUID | None = Query(default=None),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[TaskResponse]:
    return await TaskService(db).list_tasks(
        status=status, campaign_id=campaign_id, assignee_id=assignee_id
    )


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    return await TaskService(db).get_task(task_id)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    return await TaskService(db).update_task(task_id, payload, actor)


@router.post("/tasks/{task_id}/dependencies")
async def add_task_dependency(
    task_id: uuid.UUID,
    payload: TaskDependencyCreate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    return await TaskService(db).add_dependency(task_id, payload.depends_on_id, actor)


@router.post("/tasks/{task_id}/comments", response_model=TaskCommentResponse, status_code=201)
async def add_task_comment(
    task_id: uuid.UUID,
    payload: TaskCommentCreate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> TaskCommentResponse:
    return await TaskService(db).add_comment(task_id, payload, actor)


@router.get("/tasks/{task_id}/comments", response_model=list[TaskCommentResponse])
async def list_task_comments(
    task_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[TaskCommentResponse]:
    return await TaskService(db).list_comments(task_id)


@router.get("/tasks/{task_id}/activity", response_model=list[TaskActivityResponse])
async def list_task_activity(
    task_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[TaskActivityResponse]:
    return await TaskService(db).list_activity(task_id)


@router.post("/task-templates", response_model=TaskTemplateResponse, status_code=201)
async def create_task_template(
    payload: TaskTemplateCreate,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> TaskTemplateResponse:
    return await TaskService(db).create_template(payload)


@router.get("/task-templates", response_model=list[TaskTemplateResponse])
async def list_task_templates(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[TaskTemplateResponse]:
    return await TaskService(db).list_templates()


@router.post(
    "/task-templates/{template_id}/instantiate",
    response_model=list[TaskResponse],
    status_code=201,
)
async def instantiate_task_template(
    template_id: uuid.UUID,
    payload: TaskTemplateInstantiateRequest,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> list[TaskResponse]:
    return await TaskService(db).instantiate_template(template_id, payload, actor)


@router.get("/notifications", response_model=list[NotificationResponse])
async def list_notifications(
    actor: Actor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationResponse]:
    return await TaskService(db).list_my_notifications(actor)


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    _actor: Actor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> NotificationResponse:
    return await TaskService(db).mark_notification_read(notification_id)
