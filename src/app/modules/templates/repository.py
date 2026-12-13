import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.templates.models import MessageTemplate, TemplateVersion


class TemplateRepository:
    """Repository for message templates and immutable versions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, template_id: uuid.UUID) -> MessageTemplate | None:
        stmt = (
            select(MessageTemplate)
            .options(selectinload(MessageTemplate.versions))
            .where(MessageTemplate.id == template_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_name(self, name: str) -> MessageTemplate | None:
        stmt = select(MessageTemplate).where(MessageTemplate.name == name)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_version_by_id(self, version_id: uuid.UUID) -> TemplateVersion | None:
        stmt = select(TemplateVersion).where(TemplateVersion.id == version_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self) -> list[MessageTemplate]:
        stmt = (
            select(MessageTemplate)
            .options(selectinload(MessageTemplate.versions))
            .order_by(MessageTemplate.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_template_with_v1(
        self,
        *,
        name: str,
        channel: str,
        subject: str | None,
        body: str,
        variables: list[str],
    ) -> MessageTemplate:
        tmpl = MessageTemplate(name=name, channel=channel, current_version=1)
        self.session.add(tmpl)
        await self.session.flush()
        v1 = TemplateVersion(
            template_id=tmpl.id,
            version=1,
            subject=subject,
            body=body,
            variables=variables,
        )
        self.session.add(v1)
        await self.session.flush()
        await self.session.refresh(tmpl, attribute_names=["versions"])
        return tmpl

    async def add_version(
        self,
        tmpl: MessageTemplate,
        *,
        subject: str | None,
        body: str,
        variables: list[str],
    ) -> TemplateVersion:
        next_ver = tmpl.current_version + 1
        tmpl.current_version = next_ver
        ver = TemplateVersion(
            template_id=tmpl.id,
            version=next_ver,
            subject=subject,
            body=body,
            variables=variables,
        )
        self.session.add(ver)
        await self.session.flush()
        return ver
