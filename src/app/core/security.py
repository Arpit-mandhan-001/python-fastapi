import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.logging import get_logger

logger = get_logger(__name__)
_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def create_access_token(
    subject: str,
    role: str,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Create a signed short-lived JWT access token."""
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(
        payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") != "access":
            raise UnauthorizedError("Invalid token type", code="INVALID_TOKEN")
        return payload
    except jwt.ExpiredSignatureError as exc:
        logger.warning("jwt_expired")
        raise UnauthorizedError("Access token expired", code="TOKEN_EXPIRED") from exc
    except jwt.PyJWTError as exc:
        logger.warning("jwt_invalid", reason=str(exc))
        raise UnauthorizedError("Invalid access token", code="INVALID_TOKEN") from exc


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a cryptographically secure random URL-safe token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Hash an opaque token or API key with SHA-256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return (plain_key, prefix, key_hash) for a new API key."""
    prefix = f"mk_{secrets.token_hex(4)}"
    secret_part = secrets.token_urlsafe(24)
    plain_key = f"{prefix}.{secret_part}"
    return plain_key, prefix, hash_token(plain_key)


def constant_time_compare(a: str, b: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def sign_webhook_payload(timestamp: str, raw_body: bytes, secret: str | None = None) -> str:
    """Compute HMAC-SHA256 hex signature over '{timestamp}.{raw_body}'."""
    sec = (secret or get_settings().WEBHOOK_SECRET).encode("utf-8")
    message = timestamp.encode("utf-8") + b"." + raw_body
    return hmac.new(sec, message, hashlib.sha256).hexdigest()


def verify_webhook_signature(
    timestamp: str,
    raw_body: bytes,
    signature: str,
    *,
    secret: str | None = None,
    replay_window_seconds: int | None = None,
) -> None:
    """Verify webhook HMAC-SHA256 signature and timestamp replay window."""
    settings = get_settings()
    window = (
        replay_window_seconds
        if replay_window_seconds is not None
        else settings.WEBHOOK_REPLAY_WINDOW_SECONDS
    )
    try:
        ts_int = int(timestamp)
    except ValueError as exc:
        logger.warning("webhook_invalid_timestamp", timestamp=timestamp)
        raise UnauthorizedError("Invalid webhook timestamp", code="INVALID_SIGNATURE") from exc

    now = int(time.time())
    if abs(now - ts_int) > window:
        logger.warning(
            "webhook_replay_window_exceeded",
            timestamp=ts_int,
            now=now,
            window=window,
        )
        raise UnauthorizedError("Webhook timestamp outside replay window", code="STALE_WEBHOOK")

    expected = sign_webhook_payload(timestamp, raw_body, secret=secret)
    if not constant_time_compare(expected, signature):
        logger.warning("webhook_signature_mismatch")
        raise UnauthorizedError("Invalid webhook signature", code="INVALID_SIGNATURE")
