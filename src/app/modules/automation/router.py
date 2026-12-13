import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.automation.schemas import (
    AutomationRuleCreate,
    AutomationRuleResponse,
    SequenceCreate,
    SequenceEnrollmentResponse,
    SequenceEnrollRequest,
    SequenceResponse,
)
from app.modules.automation.service import AutomationService

router = APIRouter(prefix="/automation", tags=["automation"])


@router.post("/rules", response_model=AutomationRuleResponse, status_code=201)
async def create_rule(
    payload: AutomationRuleCreate,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> AutomationRuleResponse:
    return await AutomationService(db).create_rule(payload)


@router.get("/rules", response_model=list[AutomationRuleResponse])
async def list_rules(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[AutomationRuleResponse]:
    return await AutomationService(db).list_rules()


@router.post("/sequences", response_model=SequenceResponse, status_code=201)
async def create_sequence(
    payload: SequenceCreate,
    _actor: Actor = Depends(require_role(Role.MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> SequenceResponse:
    return await AutomationService(db).create_sequence(payload)


@router.get("/sequences", response_model=list[SequenceResponse])
async def list_sequences(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[SequenceResponse]:
    return await AutomationService(db).list_sequences()


@router.post(
    "/sequences/{sequence_id}/enroll",
    response_model=SequenceEnrollmentResponse,
    status_code=201,
)
async def enroll_customer(
    sequence_id: uuid.UUID,
    payload: SequenceEnrollRequest,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> SequenceEnrollmentResponse:
    return await AutomationService(db).enroll_customer(sequence_id, payload.customer_id)


@router.get(
    "/sequences/{sequence_id}/enrollments",
    response_model=list[SequenceEnrollmentResponse],
)
async def list_enrollments(
    sequence_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[SequenceEnrollmentResponse]:
    return await AutomationService(db).list_enrollments(sequence_id)
