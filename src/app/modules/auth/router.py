import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Actor, get_current_actor, require_role
from app.core.enums import Role
from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.modules.auth.schemas import (
    APIKeyCreatedResponse,
    APIKeyCreateRequest,
    APIKeyResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
    UserResponse,
    UserRoleUpdateRequest,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    payload: RegisterRequest,
    _rl: None = Depends(rate_limit("register")),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Register a new user account."""
    return await AuthService(db).register(payload)


@router.post("/login", response_model=TokenPairResponse)
async def login(
    payload: LoginRequest,
    _rl: None = Depends(rate_limit("login")),
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Authenticate with email and password to receive JWT + refresh token."""
    return await AuthService(db).login(payload)


@router.post("/refresh", response_model=TokenPairResponse)
async def refresh(
    payload: RefreshRequest,
    _rl: None = Depends(rate_limit("refresh")),
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Rotate a refresh token and issue a new token pair."""
    return await AuthService(db).refresh(payload.refresh_token)


@router.post("/logout", status_code=204)
async def logout(
    payload: LogoutRequest,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke the refresh token family."""
    await AuthService(db).logout(payload.refresh_token)


@router.get("/me")
async def me(actor: Actor = Depends(get_current_actor)) -> dict[str, str]:
    """Return the authenticated actor identity and role."""
    return {
        "actor_type": actor.actor_type.value,
        "actor_id": actor.actor_id,
        "role": actor.role.value,
    }


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    _actor: Actor = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[UserResponse]:
    """List all users (admin only)."""
    return await AuthService(db).list_users()


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user_role(
    user_id: uuid.UUID,
    payload: UserRoleUpdateRequest,
    _actor: Actor = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Update a user's role or active status (admin only)."""
    return await AuthService(db).update_user_role(user_id, payload)


@router.post("/api-keys", response_model=APIKeyCreatedResponse, status_code=201)
async def create_api_key(
    payload: APIKeyCreateRequest,
    _actor: Actor = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> APIKeyCreatedResponse:
    """Create a new API key (admin only; plain key shown once)."""
    return await AuthService(db).create_api_key(payload)


@router.get("/api-keys", response_model=list[APIKeyResponse])
async def list_api_keys(
    _actor: Actor = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[APIKeyResponse]:
    """List API keys (admin only)."""
    return await AuthService(db).list_api_keys()


@router.delete("/api-keys/{key_id}", response_model=APIKeyResponse)
async def revoke_api_key(
    key_id: uuid.UUID,
    _actor: Actor = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> APIKeyResponse:
    """Revoke an API key (admin only)."""
    return await AuthService(db).revoke_api_key(key_id)
