import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.tasks.models import (
    Notification,
    Task,
    TaskActivity,
    TaskComment,
    TaskDependency,
    TaskTemplate,
    TaskTemplateItem,
)


class TaskRepository:
    """Repository for tasks, dependencies, comments, activity, templates, and notifications."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, task_id: uuid.UUID) -> Task | None:
        stmt = select(Task).where(Task.id == task_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_tasks(
        self,
        *,
        status: str | None = None,
        campaign_id: uuid.UUID | None = None,
        assignee_id: uuid.UUID | None = None,
    ) -> list[Task]:
        stmt = select(Task).order_by(Task.created_at.desc())
        if status is not None:
            stmt = stmt.where(Task.status == status)
        if campaign_id is not None:
            stmt = stmt.where(Task.campaign_id == campaign_id)
        if assignee_id is not None:
            stmt = stmt.where(Task.assignee_id == assignee_id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, **kwargs) -> Task:
        task = Task(**kwargs)
        self.session.add(task)
        await self.session.flush()
        return task

    async def get_all_dependency_edges(self) -> dict[uuid.UUID, list[uuid.UUID]]:
        stmt = select(TaskDependency)
        rows = (await self.session.execute(stmt)).scalars().all()
        graph: dict[uuid.UUID, list[uuid.UUID]] = {}
        for edge in rows:
            graph.setdefault(edge.task_id, []).append(edge.depends_on_id)
        return graph

    async def get_dependencies_for_task(self, task_id: uuid.UUID) -> list[Task]:
        stmt = (
            select(Task)
            .join(TaskDependency, TaskDependency.depends_on_id == Task.id)
            .where(TaskDependency.task_id == task_id)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def add_dependency(
        self, task_id: uuid.UUID, depends_on_id: uuid.UUID
    ) -> None:
        self.session.add(
            TaskDependency(task_id=task_id, depends_on_id=depends_on_id)
        )
        await self.session.flush()

    async def add_comment(
        self, *, task_id: uuid.UUID, author_id: str, body: str
    ) -> TaskComment:
        c = TaskComment(task_id=task_id, author_id=author_id, body=body)
        self.session.add(c)
        await self.session.flush()
        return c

    async def list_comments(self, task_id: uuid.UUID) -> list[TaskComment]:
        stmt = (
            select(TaskComment)
            .where(TaskComment.task_id == task_id)
            .order_by(TaskComment.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def add_activity(
        self, *, task_id: uuid.UUID, actor_id: str, action: str, details: dict
    ) -> TaskActivity:
        act = TaskActivity(
            task_id=task_id, actor_id=actor_id, action=action, details=details
        )
        self.session.add(act)
        await self.session.flush()
        return act

    async def list_activity(self, task_id: uuid.UUID) -> list[TaskActivity]:
        stmt = (
            select(TaskActivity)
            .where(TaskActivity.task_id == task_id)
            .order_by(TaskActivity.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_template(
        self, *, name: str, description: str | None, items: list[dict]
    ) -> TaskTemplate:
        tmpl = TaskTemplate(name=name, description=description)
        self.session.add(tmpl)
        await self.session.flush()
        for item in items:
            self.session.add(TaskTemplateItem(template_id=tmpl.id, **item))
        await self.session.flush()
        await self.session.refresh(tmpl, attribute_names=["items"])
        return tmpl

    async def get_template(self, template_id: uuid.UUID) -> TaskTemplate | None:
        stmt = (
            select(TaskTemplate)
            .options(selectinload(TaskTemplate.items))
            .where(TaskTemplate.id == template_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_templates(self) -> list[TaskTemplate]:
        stmt = select(TaskTemplate).options(selectinload(TaskTemplate.items))
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_notification_idempotent(
        self,
        *,
        user_id: uuid.UUID,
        notif_type: str,
        ref_id: str,
        day: date,
        message: str,
    ) -> bool:
        existing = (
            await self.session.execute(
                select(Notification.id).where(
                    Notification.type == notif_type,
                    Notification.ref_id == ref_id,
                    Notification.day == day,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return False
        self.session.add(
            Notification(
                user_id=user_id,
                type=notif_type,
                ref_id=ref_id,
                day=day,
                message=message,
            )
        )
        await self.session.flush()
        return True

    async def list_notifications(self, user_id: uuid.UUID) -> list[Notification]:
        stmt = (
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_notification(self, notif_id: uuid.UUID) -> Notification | None:
        stmt = select(Notification).where(Notification.id == notif_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()
