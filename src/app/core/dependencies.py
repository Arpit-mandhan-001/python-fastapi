from dataclasses import dataclass

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ROLE_HIERARCHY, ActorType, Role
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.logging import get_logger
from app.core.security import constant_time_compare, decode_access_token, hash_token
from app.db.session import get_db
from app.modules.auth.repository import AuthRepository

logger = get_logger(__name__)


@dataclass(frozen=True)
class Actor:
    """Authenticated caller (human user or system API key)."""

    actor_type: ActorType
    actor_id: str
    role: Role


async def get_current_actor(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> Actor:
    """Authenticate request via Bearer JWT or X-API-Key header."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        payload = decode_access_token(token)
        sub = payload.get("sub")
        role_str = payload.get("role")
        if not sub or not role_str:
            raise UnauthorizedError("Malformed token claims", code="INVALID_TOKEN")
        return Actor(
            actor_type=ActorType.USER,
            actor_id=str(sub),
            role=Role(role_str),
        )

    if x_api_key:
        if "." not in x_api_key:
            raise UnauthorizedError("Invalid API key format", code="INVALID_API_KEY")
        prefix = x_api_key.split(".", 1)[0]
        repo = AuthRepository(db)
        key_row = await repo.get_api_key_by_prefix(prefix)
        if key_row is None or key_row.revoked_at is not None:
            logger.warning("api_key_auth_failed", prefix=prefix)
            raise UnauthorizedError("Invalid or revoked API key", code="INVALID_API_KEY")
        if not constant_time_compare(hash_token(x_api_key), key_row.key_hash):
            logger.warning("api_key_hash_mismatch", prefix=prefix)
            raise UnauthorizedError("Invalid API key", code="INVALID_API_KEY")
        return Actor(
            actor_type=ActorType.API_KEY,
            actor_id=str(key_row.id),
            role=Role(key_row.role),
        )

    raise UnauthorizedError("Authentication required", code="UNAUTHENTICATED")


def require_role(min_role: Role):
    """Dependency factory enforcing minimum RBAC role."""

    async def _checker(actor: Actor = Depends(get_current_actor)) -> Actor:
        if ROLE_HIERARCHY[actor.role] < ROLE_HIERARCHY[min_role]:
            logger.warning(
                "rbac_forbidden",
                actor_id=actor.actor_id,
                actor_role=actor.role.value,
                required_role=min_role.value,
            )
            raise ForbiddenError(
                f"Role '{min_role.value}' or higher is required",
                code="FORBIDDEN",
                details={"required_role": min_role.value, "actual_role": actor.role.value},
            )
        return actor

    return _checker
