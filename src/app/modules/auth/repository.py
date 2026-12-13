import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.modules.auth.models import APIKey, RefreshToken, User


class AuthRepository:
    """Repository for users, refresh tokens, and API keys."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_users(self) -> list[User]:
        stmt = select(User).order_by(User.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_user(
        self, *, email: str, password_hash: str, role: str
    ) -> User:
        user = User(email=email.lower(), password_hash=password_hash, role=role)
        self.session.add(user)
        await self.session.flush()
        return user

    async def create_refresh_token(
        self,
        *,
        user_id: uuid.UUID,
        family_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        rt = RefreshToken(
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.session.add(rt)
        await self.session.flush()
        return rt

    async def get_refresh_token_by_hash(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke_token_family(self, family_id: uuid.UUID) -> None:
        now = utc_now()
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self.session.execute(stmt)

    async def create_api_key(
        self, *, name: str, prefix: str, key_hash: str, role: str
    ) -> APIKey:
        key = APIKey(name=name, prefix=prefix, key_hash=key_hash, role=role)
        self.session.add(key)
        await self.session.flush()
        return key

    async def get_api_key_by_prefix(self, prefix: str) -> APIKey | None:
        stmt = select(APIKey).where(APIKey.prefix == prefix)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_api_key_by_id(self, key_id: uuid.UUID) -> APIKey | None:
        stmt = select(APIKey).where(APIKey.id == key_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_api_keys(self) -> list[APIKey]:
        stmt = select(APIKey).order_by(APIKey.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
