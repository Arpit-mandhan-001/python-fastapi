from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SendRequest:
    """Payload passed to a channel provider."""

    message_id: str
    idempotency_key: str
    recipient: str
    subject: str | None
    body: str


@dataclass(frozen=True)
class SendResult:
    """Outcome of a provider send attempt."""

    success: bool
    provider_message_id: str | None = None
    transient_error: bool = False
    permanent_error: bool = False
    error_message: str | None = None


class Provider(Protocol):
    """Common protocol for all email, SMS, and push providers."""

    async def send(self, request: SendRequest) -> SendResult: ...
