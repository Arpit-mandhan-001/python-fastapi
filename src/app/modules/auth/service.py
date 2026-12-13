import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError, UnauthorizedError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    generate_api_key,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.mixins import utc_now
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
    APIKeyCreatedResponse,
    APIKeyCreateRequest,
    APIKeyResponse,
    LoginRequest,
    RegisterRequest,
    TokenPairResponse,
    UserResponse,
    UserRoleUpdateRequest,
)

logger = get_logger(__name__)


class AuthService:
    """Authentication, token rotation, user management, and API key service."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = AuthRepository(session)
        self.settings = get_settings()

    async def register(self, payload: RegisterRequest) -> UserResponse:
        existing = await self.repo.get_user_by_email(payload.email)
        if existing is not None:
            logger.warning("auth_register_conflict", email=payload.email)
            raise ConflictError("Email is already registered", code="EMAIL_CONFLICT")

        pw_hash = hash_password(payload.password)
        user = await self.repo.create_user(
            email=payload.email,
            password_hash=pw_hash,
            role=payload.role.value,
        )
        logger.info("auth_user_registered", user_id=str(user.id), role=user.role)
        return UserResponse.model_validate(user)

    async def login(self, payload: LoginRequest) -> TokenPairResponse:
        user = await self.repo.get_user_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.password_hash):
            logger.warning("auth_login_failed", email=payload.email)
            raise UnauthorizedError("Invalid email or password", code="INVALID_CREDENTIALS")
        if not user.is_active:
            logger.warning("auth_login_inactive_user", user_id=str(user.id))
            raise UnauthorizedError("User account is inactive", code="USER_INACTIVE")

        family_id = uuid.uuid4()
        pair = await self._issue_token_pair(
            user_id=user.id, role=user.role, family_id=family_id
        )
        logger.info("auth_login_success", user_id=str(user.id), role=user.role)
        return pair

    async def refresh(self, refresh_token: str) -> TokenPairResponse:
        token_hash = hash_token(refresh_token)
        stored = await self.repo.get_refresh_token_by_hash(token_hash)
        if stored is None:
            logger.warning("auth_refresh_unknown_token")
            raise UnauthorizedError("Invalid refresh token", code="INVALID_REFRESH_TOKEN")

        if stored.revoked_at is not None:
            # Reuse of a rotated/revoked token revokes the entire token family
            logger.warning(
                "auth_refresh_token_reuse_detected",
                user_id=str(stored.user_id),
                family_id=str(stored.family_id),
            )
            await self.repo.revoke_token_family(stored.family_id)
            await self.repo.session.commit()
            raise UnauthorizedError(
                "Refresh token reuse detected; session family revoked",
                code="TOKEN_REUSE_DETECTED",
            )

        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            logger.warning("auth_refresh_token_expired", user_id=str(stored.user_id))
            raise UnauthorizedError("Refresh token expired", code="REFRESH_TOKEN_EXPIRED")

        user = await self.repo.get_user_by_id(stored.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("User unavailable", code="USER_INACTIVE")

        new_pair, new_rt_id = await self._issue_token_pair_with_id(
            user_id=user.id, role=user.role, family_id=stored.family_id
        )
        stored.revoked_at = utc_now()
        stored.replaced_by = new_rt_id
        logger.info(
            "auth_refresh_rotated",
            user_id=str(user.id),
            family_id=str(stored.family_id),
        )
        return new_pair

    async def logout(self, refresh_token: str) -> None:
        token_hash = hash_token(refresh_token)
        stored = await self.repo.get_refresh_token_by_hash(token_hash)
        if stored is not None:
            await self.repo.revoke_token_family(stored.family_id)
            logger.info("auth_logout_family_revoked", family_id=str(stored.family_id))

    async def list_users(self) -> list[UserResponse]:
        users = await self.repo.list_users()
        return [UserResponse.model_validate(u) for u in users]

    async def update_user_role(
        self, user_id: uuid.UUID, payload: UserRoleUpdateRequest
    ) -> UserResponse:
        user = await self.repo.get_user_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found", code="USER_NOT_FOUND")
        user.role = payload.role.value
        if payload.is_active is not None:
            user.is_active = payload.is_active
        logger.info(
            "auth_user_updated",
            user_id=str(user.id),
            role=user.role,
            is_active=user.is_active,
        )
        return UserResponse.model_validate(user)

    async def create_api_key(
        self, payload: APIKeyCreateRequest
    ) -> APIKeyCreatedResponse:
        plain_key, prefix, key_hash = generate_api_key()
        api_key = await self.repo.create_api_key(
            name=payload.name,
            prefix=prefix,
            key_hash=key_hash,
            role=payload.role.value,
        )
        logger.info(
            "api_key_created",
            key_id=str(api_key.id),
            prefix=prefix,
            role=api_key.role,
        )
        return APIKeyCreatedResponse(
            id=api_key.id,
            name=api_key.name,
            prefix=api_key.prefix,
            role=api_key.role,
            revoked_at=api_key.revoked_at,
            created_at=api_key.created_at,
            plain_key=plain_key,
        )

    async def list_api_keys(self) -> list[APIKeyResponse]:
        keys = await self.repo.list_api_keys()
        return [APIKeyResponse.model_validate(k) for k in keys]

    async def revoke_api_key(self, key_id: uuid.UUID) -> APIKeyResponse:
        api_key = await self.repo.get_api_key_by_id(key_id)
        if api_key is None:
            raise NotFoundError("API key not found", code="API_KEY_NOT_FOUND")
        if api_key.revoked_at is None:
            api_key.revoked_at = utc_now()
            logger.info("api_key_revoked", key_id=str(api_key.id), prefix=api_key.prefix)
        return APIKeyResponse.model_validate(api_key)

    async def _issue_token_pair(
        self, *, user_id: uuid.UUID, role: str, family_id: uuid.UUID
    ) -> TokenPairResponse:
        pair, _ = await self._issue_token_pair_with_id(
            user_id=user_id, role=role, family_id=family_id
        )
        return pair

    async def _issue_token_pair_with_id(
        self, *, user_id: uuid.UUID, role: str, family_id: uuid.UUID
    ) -> tuple[TokenPairResponse, uuid.UUID]:
        access_token = create_access_token(subject=str(user_id), role=role)
        plain_refresh = generate_opaque_token(32)
        expires_at = datetime.now(UTC) + timedelta(
            days=self.settings.REFRESH_TOKEN_EXPIRE_DAYS
        )
        rt = await self.repo.create_refresh_token(
            user_id=user_id,
            family_id=family_id,
            token_hash=hash_token(plain_refresh),
            expires_at=expires_at,
        )
        pair = TokenPairResponse(
            access_token=access_token,
            refresh_token=plain_refresh,
            expires_in=self.settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        return pair, rt.id
