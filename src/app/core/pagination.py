import base64
import json
import uuid
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel

from app.core.errors import DomainValidationError

T = TypeVar("T")


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    """Encode (created_at, id) sort key into an opaque base64 cursor."""
    payload = {
        "c": created_at.isoformat(),
        "i": str(row_id),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """Decode an opaque base64 cursor back to (created_at, id)."""
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
        created_at = datetime.fromisoformat(payload["c"])
        row_id = uuid.UUID(payload["i"])
        return created_at, row_id
    except Exception as exc:
        raise DomainValidationError(
            "Invalid pagination cursor",
            code="INVALID_CURSOR",
        ) from exc


class CursorPage(BaseModel, Generic[T]):
    """Standard keyset-paginated response envelope."""

    items: list[T]
    next_cursor: str | None = None
    has_more: bool = False
