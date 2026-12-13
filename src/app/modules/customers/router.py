import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.core.pagination import CursorPage
from app.db.session import get_db
from app.modules.customers.schemas import (
    ConsentEventResponse,
    ConsentInput,
    ConsentResponse,
    CustomerCreate,
    CustomerResponse,
    CustomerUpdate,
)
from app.modules.customers.service import CustomerService

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", response_model=CustomerResponse, status_code=201)
async def create_customer(
    payload: CustomerCreate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> CustomerResponse:
    """Create a new customer profile (marketer+ only)."""
    return await CustomerService(db).create_customer(payload, actor)


@router.get("", response_model=CursorPage[CustomerResponse])
async def list_customers(
    search: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    consent_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> CursorPage[CustomerResponse]:
    """List active customers using keyset pagination."""
    return await CustomerService(db).list_customers(
        search=search,
        tag=tag,
        channel=channel,
        consent_status=consent_status,
        limit=limit,
        cursor=cursor,
    )


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_customer(
    customer_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> CustomerResponse:
    """Get a single active customer by ID."""
    return await CustomerService(db).get_customer(customer_id)


@router.patch("/{customer_id}", response_model=CustomerResponse)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> CustomerResponse:
    """Update customer fields or tags (marketer+ only)."""
    return await CustomerService(db).update_customer(customer_id, payload, actor)


@router.delete("/{customer_id}", status_code=204)
async def delete_customer(
    customer_id: uuid.UUID,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Soft-delete a customer (marketer+ only)."""
    await CustomerService(db).delete_customer(customer_id, actor)


@router.put("/{customer_id}/consents", response_model=ConsentResponse)
async def set_customer_consent(
    customer_id: uuid.UUID,
    payload: ConsentInput,
    actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> ConsentResponse:
    """Update customer channel consent and append consent history event."""
    return await CustomerService(db).set_consent(customer_id, payload, actor)


@router.get("/{customer_id}/consents/events", response_model=list[ConsentEventResponse])
async def list_consent_events(
    customer_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[ConsentEventResponse]:
    """List append-only consent history for a customer."""
    return await CustomerService(db).list_consent_events(customer_id)
