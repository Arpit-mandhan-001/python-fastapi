import uuid
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor
from app.core.enums import TaskStatus
from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.db.mixins import utc_now
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import (
    NotificationResponse,
    TaskActivityResponse,
    TaskCommentCreate,
    TaskCommentResponse,
    TaskCreate,
    TaskResponse,
    TaskTemplateCreate,
    TaskTemplateInstantiateRequest,
    TaskTemplateResponse,
    TaskUpdate,
)

logger = get_logger(__name__)


def has_dependency_cycle(
    graph: dict[uuid.UUID, list[uuid.UUID]],
    task_id: uuid.UUID,
    depends_on_id: uuid.UUID,
) -> bool:
    """DFS from depends_on_id to detect if adding (task_id -> depends_on_id) forms a cycle."""
    if task_id == depends_on_id:
        return True
    visited: set[uuid.UUID] = set()
    stack = [depends_on_id]
    while stack:
        current = stack.pop()
        if current == task_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        stack.extend(graph.get(current, []))
    return False


class TaskService:
    """Business logic for tasks, dependency DAG validation, templates, and notifications."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = TaskRepository(session)

    async def create_task(self, payload: TaskCreate, actor: Actor) -> TaskResponse:
        if payload.parent_id is not None:
            await self._require_task(payload.parent_id)
        task = await self.repo.create(
            title=payload.title,
            description=payload.description,
            priority=payload.priority.value,
            due_date=payload.due_date,
            assignee_id=payload.assignee_id,
            campaign_id=payload.campaign_id,
            parent_id=payload.parent_id,
        )
        await self.repo.add_activity(
            task_id=task.id,
            actor_id=actor.actor_id,
            action="task.created",
            details={"title": task.title},
        )
        logger.info("task_created", task_id=str(task.id), title=task.title)
        return TaskResponse.model_validate(task)

    async def get_task(self, task_id: uuid.UUID) -> TaskResponse:
        return TaskResponse.model_validate(await self._require_task(task_id))

    async def list_tasks(
        self,
        *,
        status: str | None = None,
        campaign_id: uuid.UUID | None = None,
        assignee_id: uuid.UUID | None = None,
    ) -> list[TaskResponse]:
        rows = await self.repo.list_tasks(
            status=status, campaign_id=campaign_id, assignee_id=assignee_id
        )
        return [TaskResponse.model_validate(r) for r in rows]

    async def update_task(
        self, task_id: uuid.UUID, payload: TaskUpdate, actor: Actor
    ) -> TaskResponse:
        task = await self._require_task(task_id)

        if payload.status == TaskStatus.DONE:
            deps = await self.repo.get_dependencies_for_task(task.id)
            incomplete = [d for d in deps if d.status != TaskStatus.DONE.value]
            if incomplete:
                logger.warning(
                    "task_complete_blocked_by_dependencies",
                    task_id=str(task.id),
                    blocking_ids=[str(d.id) for d in incomplete],
                )
                raise ConflictError(
                    "Cannot complete task while dependencies are not done",
                    code="INCOMPLETE_DEPENDENCIES",
                    details={"blocking_task_ids": [str(d.id) for d in incomplete]},
                )

        changes: dict = {}
        for field in ("title", "description", "due_date", "assignee_id"):
            val = getattr(payload, field)
            if val is not None:
                setattr(task, field, val)
                changes[field] = str(val)
        if payload.status is not None:
            changes["status"] = {"from": task.status, "to": payload.status.value}
            task.status = payload.status.value
        if payload.priority is not None:
            changes["priority"] = payload.priority.value
            task.priority = payload.priority.value

        await self.repo.add_activity(
            task_id=task.id,
            actor_id=actor.actor_id,
            action="task.updated",
            details=changes,
        )
        logger.info("task_updated", task_id=str(task.id), changes=list(changes.keys()))
        return TaskResponse.model_validate(task)

    async def add_dependency(
        self, task_id: uuid.UUID, depends_on_id: uuid.UUID, actor: Actor
    ) -> dict[str, str]:
        await self._require_task(task_id)
        await self._require_task(depends_on_id)
        graph = await self.repo.get_all_dependency_edges()
        if depends_on_id in graph.get(task_id, []):
            return {"status": "already_exists"}
        if has_dependency_cycle(graph, task_id, depends_on_id):
            logger.warning(
                "task_dependency_cycle_rejected",
                task_id=str(task_id),
                depends_on_id=str(depends_on_id),
            )
            raise ConflictError(
                "Adding this dependency would create a cycle",
                code="DEPENDENCY_CYCLE",
            )
        await self.repo.add_dependency(task_id, depends_on_id)
        await self.repo.add_activity(
            task_id=task_id,
            actor_id=actor.actor_id,
            action="task.dependency_added",
            details={"depends_on_id": str(depends_on_id)},
        )
        logger.info(
            "task_dependency_added",
            task_id=str(task_id),
            depends_on_id=str(depends_on_id),
        )
        return {"status": "added"}

    async def add_comment(
        self, task_id: uuid.UUID, payload: TaskCommentCreate, actor: Actor
    ) -> TaskCommentResponse:
        await self._require_task(task_id)
        comment = await self.repo.add_comment(
            task_id=task_id, author_id=actor.actor_id, body=payload.body
        )
        await self.repo.add_activity(
            task_id=task_id,
            actor_id=actor.actor_id,
            action="task.commented",
            details={"comment_id": str(comment.id)},
        )
        return TaskCommentResponse.model_validate(comment)

    async def list_comments(self, task_id: uuid.UUID) -> list[TaskCommentResponse]:
        await self._require_task(task_id)
        return [
            TaskCommentResponse.model_validate(c)
            for c in await self.repo.list_comments(task_id)
        ]

    async def list_activity(self, task_id: uuid.UUID) -> list[TaskActivityResponse]:
        await self._require_task(task_id)
        return [
            TaskActivityResponse.model_validate(a)
            for a in await self.repo.list_activity(task_id)
        ]

    async def create_template(
        self, payload: TaskTemplateCreate
    ) -> TaskTemplateResponse:
        tmpl = await self.repo.create_template(
            name=payload.name,
            description=payload.description,
            items=[
                {
                    "title": i.title,
                    "priority": i.priority.value,
                    "relative_due_days": i.relative_due_days,
                }
                for i in payload.items
            ],
        )
        logger.info("task_template_created", template_id=str(tmpl.id), name=tmpl.name)
        return TaskTemplateResponse.model_validate(tmpl)

    async def list_templates(self) -> list[TaskTemplateResponse]:
        return [
            TaskTemplateResponse.model_validate(t)
            for t in await self.repo.list_templates()
        ]

    async def instantiate_template(
        self,
        template_id: uuid.UUID,
        payload: TaskTemplateInstantiateRequest,
        actor: Actor,
    ) -> list[TaskResponse]:
        tmpl = await self.repo.get_template(template_id)
        if tmpl is None:
            raise NotFoundError("Task template not found", code="TASK_TEMPLATE_NOT_FOUND")
        now = utc_now()
        created: list[Task] = []
        for item in tmpl.items:
            t = await self.repo.create(
                title=item.title,
                priority=item.priority,
                due_date=now + timedelta(days=item.relative_due_days),
                campaign_id=payload.campaign_id,
                assignee_id=payload.assignee_id,
            )
            await self.repo.add_activity(
                task_id=t.id,
                actor_id=actor.actor_id,
                action="task.created_from_template",
                details={"template_id": str(tmpl.id)},
            )
            created.append(t)
        logger.info(
            "task_template_instantiated",
            template_id=str(tmpl.id),
            tasks_created=len(created),
        )
        return [TaskResponse.model_validate(t) for t in created]

    async def list_my_notifications(self, actor: Actor) -> list[NotificationResponse]:
        try:
            user_id = uuid.UUID(actor.actor_id)
        except ValueError:
            return []
        return [
            NotificationResponse.model_validate(n)
            for n in await self.repo.list_notifications(user_id)
        ]

    async def mark_notification_read(self, notif_id: uuid.UUID) -> NotificationResponse:
        notif = await self.repo.get_notification(notif_id)
        if notif is None:
            raise NotFoundError("Notification not found", code="NOTIFICATION_NOT_FOUND")
        notif.read_at = utc_now()
        return NotificationResponse.model_validate(notif)

    async def _require_task(self, task_id: uuid.UUID) -> Task:
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError("Task not found", code="TASK_NOT_FOUND")
        return task
