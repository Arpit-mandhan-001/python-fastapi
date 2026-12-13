import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.db import all_models as _all_models  # noqa: F401
from app.db.base import Base
from app.db.engine import dispose_engine, get_engine
from app.events.handlers.automation import register_event_handlers
from app.modules.analytics.router import router as analytics_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.automation.router import router as automation_router
from app.modules.campaigns.router import router as campaigns_router
from app.modules.customers.router import router as customers_router
from app.modules.health.router import router as health_router
from app.modules.imports.router import router as imports_router
from app.modules.messaging.router import router as messaging_router
from app.modules.reports.router import router as reports_router
from app.modules.segments.router import router as segments_router
from app.modules.tasks.router import router as tasks_router
from app.modules.templates.router import router as templates_router
from app.modules.webhooks.router import router as webhooks_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_JSON)
    register_event_handlers()
    if settings.APP_ENV == "development" and settings.DATABASE_URL.startswith("sqlite"):
        # Auto-create tables for zero-config local SQLite development
        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("sqlite_dev_schema_ensured")
    logger.info("application_startup", app_name=settings.APP_NAME, env=settings.APP_ENV)
    yield
    await dispose_engine()
    logger.info("application_shutdown")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    register_event_handlers()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Modular monolith marketing operations backend.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        logger.info(
            "http_request_started",
            method=request.method,
            path=str(request.url.path),
        )
        try:
            response = await call_next(request)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            logger.info(
                "http_request_completed",
                method=request.method,
                path=str(request.url.path),
                status_code=response.status_code,
                duration_ms=elapsed_ms,
            )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(audit_router)
    app.include_router(customers_router)
    app.include_router(segments_router)
    app.include_router(templates_router)
    app.include_router(imports_router)
    app.include_router(campaigns_router)
    app.include_router(messaging_router)
    app.include_router(tasks_router)
    app.include_router(automation_router)
    app.include_router(webhooks_router)
    app.include_router(analytics_router)
    app.include_router(reports_router)

    return app


app = create_app()
