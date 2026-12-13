from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Marketing Operations Backend"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True

    DATABASE_URL: str = "sqlite+aiosqlite:///./marketing_ops.db"
    DATABASE_ECHO: bool = False

    JWT_SECRET_KEY: str = "dev-secret-change-in-production-at-least-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    WEBHOOK_SECRET: str = "dev-webhook-hmac-secret-change-me"
    WEBHOOK_REPLAY_WINDOW_SECONDS: int = 300

    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_MAX_REQUESTS: int = 20

    WORKER_POLL_INTERVAL_SECONDS: float = 1.0
    WORKER_BATCH_SIZE: int = 25
    WORKER_MAX_CONCURRENCY: int = 10
    WORKER_STALE_LOCK_SECONDS: int = 120
    WORKER_HEARTBEAT_TTL_SECONDS: int = 60
    WORKER_MAX_ATTEMPTS: int = 5

    PROVIDER_SEED: int = 42
    PROVIDER_FAILURE_RATE: float = 0.05
    PROVIDER_BOUNCE_RATE: float = 0.02
    PROVIDER_MIN_LATENCY_MS: int = 10
    PROVIDER_MAX_LATENCY_MS: int = 50

    STORAGE_DIR: Path = Path("./storage")


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
