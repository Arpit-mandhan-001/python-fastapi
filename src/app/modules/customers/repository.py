import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import Channel, ConsentStatus
from app.db.mixins import utc_now
from app.modules.customers.models import (
    Consent,
    ConsentEvent,
    Customer,
    CustomerTag,
    Tag,
)


def eligible_audience_query(channel: Channel | str) -> Select[uuid.UUID]:
    """Single source of truth for selecting customers eligible on a channel.

    Enforces deleted_at IS NULL and opted_in consent for the given channel.
    """
    ch = channel.value if isinstance(channel, Channel) else channel
    return (
        select(Customer.id)
        .join(Consent, Consent.customer_id == Customer.id)
        .where(
            Customer.deleted_at.is_(None),
            Consent.channel == ch,
            Consent.status == ConsentStatus.OPTED_IN.value,
        )
    )


class CustomerRepository:
    """Repository for customers, tags, and consents."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_active_by_id(self, customer_id: uuid.UUID) -> Customer | None:
        stmt = (
            select(Customer)
            .options(selectinload(Customer.tags), selectinload(Customer.consents))
            .where(Customer.id == customer_id, Customer.deleted_at.is_(None))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_by_email(self, email: str) -> Customer | None:
        stmt = select(Customer).where(
            func.lower(Customer.email) == email.lower(),
            Customer.deleted_at.is_(None),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def is_customer_eligible(self, customer_id: uuid.UUID, channel: str) -> bool:
        """Re-check eligibility (not deleted + opted_in) right before sending."""
        stmt = eligible_audience_query(channel).where(Customer.id == customer_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def list_customers(
        self,
        *,
        search: str | None = None,
        tag: str | None = None,
        channel: str | None = None,
        consent_status: str | None = None,
        limit: int = 50,
        cursor: tuple[datetime, uuid.UUID] | None = None,
    ) -> list[Customer]:
        stmt = (
            select(Customer)
            .options(selectinload(Customer.tags), selectinload(Customer.consents))
            .where(Customer.deleted_at.is_(None))
        )
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(
                or_(
                    Customer.email.ilike(pattern),
                    Customer.first_name.ilike(pattern),
                    Customer.last_name.ilike(pattern),
                )
            )
        if tag:
            stmt = stmt.join(CustomerTag, CustomerTag.customer_id == Customer.id).join(
                Tag, Tag.id == CustomerTag.tag_id
            ).where(Tag.name == tag)
        if channel and consent_status:
            stmt = stmt.join(Consent, Consent.customer_id == Customer.id).where(
                Consent.channel == channel,
                Consent.status == consent_status,
            )
        if cursor is not None:
            c_dt, c_id = cursor
            stmt = stmt.where(
                or_(
                    Customer.created_at < c_dt,
                    and_(Customer.created_at == c_dt, Customer.id < c_id),
                )
            )
        stmt = stmt.order_by(Customer.created_at.desc(), Customer.id.desc()).limit(
            limit + 1
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def get_or_create_tags(self, names: list[str]) -> list[Tag]:
        if not names:
            return []
        clean_names = sorted({n.strip().lower() for n in names if n.strip()})
        if not clean_names:
            return []
        stmt = select(Tag).where(Tag.name.in_(clean_names))
        existing = {t.name: t for t in (await self.session.execute(stmt)).scalars().all()}
        tags: list[Tag] = []
        for name in clean_names:
            tag = existing.get(name)
            if tag is None:
                tag = Tag(name=name)
                self.session.add(tag)
                await self.session.flush()
            tags.append(tag)
        return tags

    async def create(
        self,
        *,
        email: str,
        first_name: str | None,
        last_name: str | None,
        phone: str | None,
        attributes: dict[str, Any],
        tags: list[Tag],
    ) -> Customer:
        customer = Customer(
            email=email.lower(),
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            attributes=attributes,
            tags=tags,
        )
        self.session.add(customer)
        await self.session.flush()
        return customer

    async def upsert_consent(
        self,
        *,
        customer_id: uuid.UUID,
        channel: str,
        status: str,
        source: str,
    ) -> Consent:
        stmt = select(Consent).where(
            Consent.customer_id == customer_id,
            Consent.channel == channel,
        )
        consent = (await self.session.execute(stmt)).scalar_one_or_none()
        now = utc_now()
        if consent is None:
            consent = Consent(
                customer_id=customer_id,
                channel=channel,
                status=status,
                source=source,
                updated_at=now,
            )
            self.session.add(consent)
        else:
            consent.status = status
            consent.source = source
            consent.updated_at = now

        event = ConsentEvent(
            customer_id=customer_id,
            channel=channel,
            status=status,
            source=source,
            occurred_at=now,
        )
        self.session.add(event)
        await self.session.flush()
        return consent

    async def list_consent_events(
        self, customer_id: uuid.UUID
    ) -> list[ConsentEvent]:
        stmt = (
            select(ConsentEvent)
            .where(ConsentEvent.customer_id == customer_id)
            .order_by(ConsentEvent.occurred_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
