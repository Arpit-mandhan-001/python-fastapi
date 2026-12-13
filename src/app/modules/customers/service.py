import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor
from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.core.pagination import CursorPage, decode_cursor, encode_cursor
from app.db.mixins import utc_now
from app.events.bus import event_bus
from app.modules.audit.service import AuditService
from app.modules.customers.models import Customer
from app.modules.customers.repository import CustomerRepository
from app.modules.customers.schemas import (
    ConsentEventResponse,
    ConsentInput,
    ConsentResponse,
    CustomerCreate,
    CustomerResponse,
    CustomerUpdate,
)

logger = get_logger(__name__)


class CustomerService:
    """Business logic for customers, tags, consents, and transactional audit logging."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CustomerRepository(session)
        self.audit = AuditService(session)

    async def create_customer(
        self, payload: CustomerCreate, actor: Actor
    ) -> CustomerResponse:
        existing = await self.repo.get_active_by_email(payload.email)
        if existing is not None:
            logger.warning("customer_email_conflict", email=payload.email)
            raise ConflictError(
                "An active customer with this email already exists",
                code="EMAIL_CONFLICT",
            )

        tags = await self.repo.get_or_create_tags(payload.tags)
        customer = await self.repo.create(
            email=payload.email,
            first_name=payload.first_name,
            last_name=payload.last_name,
            phone=payload.phone,
            attributes=payload.attributes,
            tags=tags,
        )
        for c in payload.consents:
            await self.repo.upsert_consent(
                customer_id=customer.id,
                channel=c.channel.value,
                status=c.status.value,
                source=c.source,
            )

        await self.session.refresh(customer, attribute_names=["tags", "consents"])
        await self.audit.record(
            actor_type=actor.actor_type.value,
            actor_id=actor.actor_id,
            action="customer.create",
            target_type="customer",
            target_id=str(customer.id),
            changes={"email": customer.email, "tags": payload.tags},
        )
        await event_bus.publish(
            self.session,
            "customer.created",
            {"customer_id": str(customer.id), "email": customer.email},
        )
        logger.info("customer_created", customer_id=str(customer.id), email=customer.email)
        return CustomerResponse.model_validate(customer)

    async def get_customer(self, customer_id: uuid.UUID) -> CustomerResponse:
        customer = await self._require_customer(customer_id)
        return CustomerResponse.model_validate(customer)

    async def list_customers(
        self,
        *,
        search: str | None = None,
        tag: str | None = None,
        channel: str | None = None,
        consent_status: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> CursorPage[CustomerResponse]:
        decoded = decode_cursor(cursor) if cursor else None
        rows = await self.repo.list_customers(
            search=search,
            tag=tag,
            channel=channel,
            consent_status=consent_status,
            limit=limit,
            cursor=decoded,
        )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = (
            encode_cursor(items[-1].created_at, items[-1].id)
            if has_more and items
            else None
        )
        logger.info("customers_listed", count=len(items), has_more=has_more, search=search)
        return CursorPage(
            items=[CustomerResponse.model_validate(c) for c in items],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def update_customer(
        self, customer_id: uuid.UUID, payload: CustomerUpdate, actor: Actor
    ) -> CustomerResponse:
        customer = await self._require_customer(customer_id)
        changes: dict = {}

        if payload.email is not None and payload.email.lower() != customer.email:
            conflict = await self.repo.get_active_by_email(payload.email)
            if conflict is not None and conflict.id != customer.id:
                raise ConflictError("Email already in use", code="EMAIL_CONFLICT")
            changes["email"] = {"from": customer.email, "to": payload.email.lower()}
            customer.email = payload.email.lower()

        for field in ("first_name", "last_name", "phone", "attributes"):
            val = getattr(payload, field)
            if val is not None:
                changes[field] = {"from": getattr(customer, field), "to": val}
                setattr(customer, field, val)

        if payload.tags is not None:
            customer.tags = await self.repo.get_or_create_tags(payload.tags)
            changes["tags"] = payload.tags

        await self.session.flush()
        await self.session.refresh(customer, attribute_names=["tags", "consents"])
        await self.audit.record(
            actor_type=actor.actor_type.value,
            actor_id=actor.actor_id,
            action="customer.update",
            target_type="customer",
            target_id=str(customer.id),
            changes=changes,
        )
        logger.info("customer_updated", customer_id=str(customer.id), fields=list(changes.keys()))
        return CustomerResponse.model_validate(customer)

    async def delete_customer(self, customer_id: uuid.UUID, actor: Actor) -> None:
        customer = await self._require_customer(customer_id)
        customer.deleted_at = utc_now()
        await self.session.flush()
        await self.audit.record(
            actor_type=actor.actor_type.value,
            actor_id=actor.actor_id,
            action="customer.delete",
            target_type="customer",
            target_id=str(customer.id),
            changes={"deleted_at": customer.deleted_at.isoformat()},
        )
        logger.info("customer_soft_deleted", customer_id=str(customer.id))

    async def set_consent(
        self, customer_id: uuid.UUID, payload: ConsentInput, actor: Actor
    ) -> ConsentResponse:
        await self._require_customer(customer_id)
        consent = await self.repo.upsert_consent(
            customer_id=customer_id,
            channel=payload.channel.value,
            status=payload.status.value,
            source=payload.source,
        )
        await self.audit.record(
            actor_type=actor.actor_type.value,
            actor_id=actor.actor_id,
            action="customer.consent",
            target_type="customer",
            target_id=str(customer_id),
            changes={
                "channel": payload.channel.value,
                "status": payload.status.value,
                "source": payload.source,
            },
        )
        logger.info(
            "customer_consent_updated",
            customer_id=str(customer_id),
            channel=payload.channel.value,
            status=payload.status.value,
        )
        return ConsentResponse.model_validate(consent)

    async def list_consent_events(
        self, customer_id: uuid.UUID
    ) -> list[ConsentEventResponse]:
        await self._require_customer(customer_id)
        events = await self.repo.list_consent_events(customer_id)
        return [ConsentEventResponse.model_validate(e) for e in events]

    async def _require_customer(self, customer_id: uuid.UUID) -> Customer:
        customer = await self.repo.get_active_by_id(customer_id)
        if customer is None:
            raise NotFoundError("Customer not found", code="CUSTOMER_NOT_FOUND")
        return customer
