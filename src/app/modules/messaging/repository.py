import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import MessageStatus
from app.db.mixins import utc_now
from app.modules.messaging.models import (
    Job,
    Message,
    MessageEvent,
    WorkerHeartbeat,
)


class MessagingRepository:
    """Repository for message queue claiming, reaper, events, jobs, and heartbeats."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_message(self, message_id: uuid.UUID) -> Message | None:
        stmt = select(Message).where(Message.id == message_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_messages(
        self,
        *,
        campaign_id: uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[Message]:
        stmt = select(Message).order_by(Message.created_at.desc()).limit(limit)
        if campaign_id is not None:
            stmt = stmt.where(Message.campaign_id == campaign_id)
        if status is not None:
            stmt = stmt.where(Message.status == status)
        return list((await self.session.execute(stmt)).scalars().all())

    async def claim_due_messages(
        self, *, worker_id: str, batch_size: int
    ) -> list[Message]:
        now = utc_now()
        dialect = self.session.bind.dialect.name if self.session.bind else "sqlite"

        if dialect == "postgresql":
            sql = text(
                """
                UPDATE messages
                SET status = :sending,
                    locked_by = :worker_id,
                    locked_at = :now,
                    attempts = attempts + 1,
                    updated_at = :now
                WHERE id IN (
                    SELECT id FROM messages
                    WHERE status = :queued AND next_attempt_at <= :now
                    ORDER BY next_attempt_at ASC
                    LIMIT :batch_size
                    FOR UPDATE SKIP LOCKED
                )
                RETURNING id
                """
            )
            res = await self.session.execute(
                sql,
                {
                    "sending": MessageStatus.SENDING.value,
                    "queued": MessageStatus.QUEUED.value,
                    "worker_id": worker_id,
                    "now": now,
                    "batch_size": batch_size,
                },
            )
            claimed_ids = [row[0] for row in res.fetchall()]
            if not claimed_ids:
                return []
            stmt = select(Message).where(Message.id.in_(claimed_ids))
            return list((await self.session.execute(stmt)).scalars().all())

        # SQLite fallback for local dev/tests
        sub = (
            select(Message.id)
            .where(
                Message.status == MessageStatus.QUEUED.value,
                Message.next_attempt_at <= now,
            )
            .order_by(Message.next_attempt_at.asc())
            .limit(batch_size)
        )
        ids = list((await self.session.execute(sub)).scalars().all())
        if not ids:
            return []
        await self.session.execute(
            update(Message)
            .where(Message.id.in_(ids), Message.status == MessageStatus.QUEUED.value)
            .values(
                status=MessageStatus.SENDING.value,
                locked_by=worker_id,
                locked_at=now,
                attempts=Message.attempts + 1,
                updated_at=now,
            )
        )
        stmt = select(Message).where(Message.id.in_(ids))
        return list((await self.session.execute(stmt)).scalars().all())

    async def reap_stale_sending(self, stale_seconds: int) -> int:
        cutoff = utc_now() - timedelta(seconds=stale_seconds)
        stmt = (
            update(Message)
            .where(
                Message.status == MessageStatus.SENDING.value,
                Message.locked_at < cutoff,
            )
            .values(
                status=MessageStatus.QUEUED.value,
                locked_by=None,
                locked_at=None,
                next_attempt_at=utc_now(),
            )
        )
        res = await self.session.execute(stmt)
        return int(getattr(res, "rowcount", 0) or 0)

    async def record_event_idempotent(
        self,
        *,
        message_id: uuid.UUID,
        event_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> bool:
        """Insert MessageEvent if event_id is new. Returns True if inserted, False if duplicate."""
        existing = (
            await self.session.execute(
                select(MessageEvent.id).where(MessageEvent.event_id == event_id)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return False
        evt = MessageEvent(
            message_id=message_id,
            event_id=event_id,
            type=event_type,
            payload=payload or {},
        )
        self.session.add(evt)
        await self.session.flush()
        return True

    async def enqueue_job(
        self,
        *,
        job_type: str,
        payload: dict[str, Any],
        unique_key: str | None = None,
        run_at: datetime | None = None,
    ) -> tuple[Job, bool]:
        if unique_key is not None:
            existing = (
                await self.session.execute(
                    select(Job).where(Job.unique_key == unique_key)
                )
            ).scalar_one_or_none()
            if existing is not None:
                return existing, False
        job = Job(
            type=job_type,
            payload=payload,
            unique_key=unique_key,
            run_at=run_at or utc_now(),
        )
        self.session.add(job)
        await self.session.flush()
        return job, True

    async def get_job(self, job_id: uuid.UUID) -> Job | None:
        stmt = select(Job).where(Job.id == job_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_jobs(
        self, *, status: str | None = None, job_type: str | None = None, limit: int = 50
    ) -> list[Job]:
        stmt = select(Job).order_by(Job.created_at.desc()).limit(limit)
        if status is not None:
            stmt = stmt.where(Job.status == status)
        if job_type is not None:
            stmt = stmt.where(Job.type == job_type)
        return list((await self.session.execute(stmt)).scalars().all())

    async def upsert_heartbeat(
        self, *, worker_id: str, worker_type: str, details: dict[str, Any] | None = None
    ) -> None:
        now = utc_now()
        hb = (
            await self.session.execute(
                select(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == worker_id)
            )
        ).scalar_one_or_none()
        if hb is None:
            hb = WorkerHeartbeat(
                worker_id=worker_id,
                worker_type=worker_type,
                last_seen_at=now,
                details=details or {},
            )
            self.session.add(hb)
        else:
            hb.last_seen_at = now
            hb.worker_type = worker_type
            if details is not None:
                hb.details = details
        await self.session.flush()

    async def has_recent_worker_heartbeat(self, ttl_seconds: int) -> bool:
        cutoff = utc_now() - timedelta(seconds=ttl_seconds)
        stmt = select(WorkerHeartbeat.worker_id).where(
            WorkerHeartbeat.last_seen_at >= cutoff
        )
        return (await self.session.execute(stmt)).first() is not None
