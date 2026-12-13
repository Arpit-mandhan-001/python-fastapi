from app.core.config import get_settings
from app.core.enums import Channel
from app.providers.base import Provider
from app.providers.email import MockEmailProvider
from app.providers.push import MockPushProvider
from app.providers.sms import MockSMSProvider


class ProviderRegistry:
    """Resolves a messaging channel to its configured Provider implementation."""

    def __init__(self) -> None:
        settings = get_settings()
        common = {
            "seed": settings.PROVIDER_SEED,
            "failure_rate": settings.PROVIDER_FAILURE_RATE,
            "bounce_rate": settings.PROVIDER_BOUNCE_RATE,
            "min_latency_ms": settings.PROVIDER_MIN_LATENCY_MS,
            "max_latency_ms": settings.PROVIDER_MAX_LATENCY_MS,
        }
        self._providers: dict[str, Provider] = {
            Channel.EMAIL.value: MockEmailProvider(**common),
            Channel.SMS.value: MockSMSProvider(**common),
            Channel.PUSH.value: MockPushProvider(**common),
        }

    def get(self, channel: Channel | str) -> Provider:
        key = channel.value if isinstance(channel, Channel) else channel
        if key not in self._providers:
            raise ValueError(f"Unsupported provider channel: {key}")
        return self._providers[key]


provider_registry = ProviderRegistry()
