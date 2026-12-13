import uuid
from typing import Any

from jinja2 import TemplateError
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.core.logging import get_logger
from app.modules.templates.models import MessageTemplate
from app.modules.templates.repository import TemplateRepository
from app.modules.templates.schemas import (
    TemplateCreate,
    TemplateNewVersionRequest,
    TemplatePreviewRequest,
    TemplatePreviewResponse,
    TemplateResponse,
    TemplateVersionResponse,
)

logger = get_logger(__name__)
_sandbox_env = SandboxedEnvironment(autoescape=True)


def render_template_safely(
    subject: str | None, body: str, context: dict[str, Any]
) -> tuple[str | None, str]:
    """Render subject and body using a sandboxed Jinja2 environment."""
    try:
        rendered_subject = (
            _sandbox_env.from_string(subject).render(**context)
            if subject is not None
            else None
        )
        rendered_body = _sandbox_env.from_string(body).render(**context)
        return rendered_subject, rendered_body
    except TemplateError as exc:
        logger.warning("template_render_failed", error=str(exc))
        raise DomainValidationError(
            f"Template rendering error: {exc}",
            code="TEMPLATE_RENDER_ERROR",
        ) from exc


class TemplateService:
    """Business logic for message templates, immutable versions, and safe preview."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = TemplateRepository(session)

    async def create_template(self, payload: TemplateCreate) -> TemplateResponse:
        if await self.repo.get_by_name(payload.name) is not None:
            raise ConflictError("Template name already exists", code="TEMPLATE_CONFLICT")
        # Validate Jinja syntax upfront
        render_template_safely(payload.subject, payload.body, {})
        tmpl = await self.repo.create_template_with_v1(
            name=payload.name,
            channel=payload.channel.value,
            subject=payload.subject,
            body=payload.body,
            variables=payload.variables,
        )
        logger.info("template_created", template_id=str(tmpl.id), name=tmpl.name)
        return TemplateResponse.model_validate(tmpl)

    async def add_version(
        self, template_id: uuid.UUID, payload: TemplateNewVersionRequest
    ) -> TemplateVersionResponse:
        tmpl = await self._require_template(template_id)
        render_template_safely(payload.subject, payload.body, {})
        ver = await self.repo.add_version(
            tmpl,
            subject=payload.subject,
            body=payload.body,
            variables=payload.variables,
        )
        logger.info(
            "template_version_created",
            template_id=str(tmpl.id),
            version=ver.version,
        )
        return TemplateVersionResponse.model_validate(ver)

    async def get_template(self, template_id: uuid.UUID) -> TemplateResponse:
        tmpl = await self._require_template(template_id)
        return TemplateResponse.model_validate(tmpl)

    async def list_templates(self) -> list[TemplateResponse]:
        rows = await self.repo.list_all()
        return [TemplateResponse.model_validate(r) for r in rows]

    async def preview_template(
        self, template_id: uuid.UUID, payload: TemplatePreviewRequest
    ) -> TemplatePreviewResponse:
        tmpl = await self._require_template(template_id)
        target_version = payload.version or tmpl.current_version
        ver_obj = next((v for v in tmpl.versions if v.version == target_version), None)
        if ver_obj is None:
            raise NotFoundError(
                f"Template version {target_version} not found",
                code="TEMPLATE_VERSION_NOT_FOUND",
            )
        subj, body = render_template_safely(
            ver_obj.subject, ver_obj.body, payload.context
        )
        logger.info(
            "template_preview_rendered",
            template_id=str(tmpl.id),
            version=target_version,
        )
        return TemplatePreviewResponse(subject=subj, body=body)

    async def _require_template(self, template_id: uuid.UUID) -> MessageTemplate:
        tmpl = await self.repo.get_by_id(template_id)
        if tmpl is None:
            raise NotFoundError("Template not found", code="TEMPLATE_NOT_FOUND")
        return tmpl
