from sqlalchemy import select

from app.core.enums import CampaignStatus, TaskStatus
from app.core.logging import get_logger
from app.db.mixins import utc_now
from app.db.session import async_session_scope
from app.modules.automation.service import AutomationService
from app.modules.campaigns.models import Campaign
from app.modules.campaigns.service import CampaignService
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository

logger = get_logger(__name__)


async def run_scheduler_tick() -> dict[str, int]:
    """Run one idempotent scheduler pass across campaigns, tasks, and sequences."""
    now = utc_now()
    today = now.date()
    launched_campaigns = 0
    overdue_notifications = 0
    sequence_steps = 0

    async with async_session_scope() as session:
        # 1. Due scheduled campaigns
        due_campaigns = (
            await session.execute(
                select(Campaign.id).where(
                    Campaign.status == CampaignStatus.SCHEDULED.value,
                    Campaign.scheduled_at.is_not(None),
                    Campaign.scheduled_at <= now,
                )
            )
        ).scalars().all()
        c_service = CampaignService(session)
        for cid in due_campaigns:
            try:
                await c_service.launch(cid)
                launched_campaigns += 1
            except Exception as exc:
                logger.warning(
                    "scheduler_campaign_launch_failed",
                    campaign_id=str(cid),
                    error=str(exc),
                )

        # 2. Overdue tasks -> idempotent notifications
        overdue_tasks = (
            await session.execute(
                select(Task).where(
                    Task.status != TaskStatus.DONE.value,
                    Task.due_date.is_not(None),
                    Task.due_date < now,
                    Task.assignee_id.is_not(None),
                )
            )
        ).scalars().all()
        t_repo = TaskRepository(session)
        for task in overdue_tasks:
            if task.assignee_id is not None:
                created = await t_repo.create_notification_idempotent(
                    user_id=task.assignee_id,
                    notif_type="task_overdue",
                    ref_id=str(task.id),
                    day=today,
                    message=f"Task '{task.title}' is overdue.",
                )
                if created:
                    overdue_notifications += 1

        # 3. Due sequence enrollments
        sequence_steps = await AutomationService(session).advance_due_enrollments()

    if launched_campaigns or overdue_notifications or sequence_steps:
        logger.info(
            "scheduler_tick_completed",
            launched_campaigns=launched_campaigns,
            overdue_notifications=overdue_notifications,
            sequence_steps=sequence_steps,
        )
    return {
        "launched_campaigns": launched_campaigns,
        "overdue_notifications": overdue_notifications,
        "sequence_steps": sequence_steps,
    }
