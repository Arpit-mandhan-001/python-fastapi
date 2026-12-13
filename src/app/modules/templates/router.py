import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, require_role
from app.core.enums import Role
from app.db.session import get_db
from app.modules.templates.schemas import (
    TemplateCreate,
    TemplateNewVersionRequest,
    TemplatePreviewRequest,
    TemplatePreviewResponse,
    TemplateResponse,
    TemplateVersionResponse,
)
from app.modules.templates.service import TemplateService

router = APIRouter(prefix="/templates", tags=["templates"])


@router.post("", response_model=TemplateResponse, status_code=201)
async def create_template(
    payload: TemplateCreate,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> TemplateResponse:
    """Create a message template with version 1."""
    return await TemplateService(db).create_template(payload)


@router.get("", response_model=list[TemplateResponse])
async def list_templates(
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> list[TemplateResponse]:
    """List all message templates and their versions."""
    return await TemplateService(db).list_templates()


@router.get("/{template_id}", response_model=TemplateResponse)
async def get_template(
    template_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> TemplateResponse:
    """Get template details and versions."""
    return await TemplateService(db).get_template(template_id)


@router.post("/{template_id}/versions", response_model=TemplateVersionResponse, status_code=201)
async def add_template_version(
    template_id: uuid.UUID,
    payload: TemplateNewVersionRequest,
    _actor: Actor = Depends(require_role(Role.MARKETER)),
    db: AsyncSession = Depends(get_db),
) -> TemplateVersionResponse:
    """Create a new immutable version of an existing template."""
    return await TemplateService(db).add_version(template_id, payload)


@router.post("/{template_id}/preview", response_model=TemplatePreviewResponse)
async def preview_template(
    template_id: uuid.UUID,
    payload: TemplatePreviewRequest,
    _actor: Actor = Depends(require_role(Role.VIEWER)),
    db: AsyncSession = Depends(get_db),
) -> TemplatePreviewResponse:
    """Safely render a template version with sample context variables."""
    return await TemplateService(db).preview_template(template_id, payload)
