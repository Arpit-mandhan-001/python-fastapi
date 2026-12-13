import asyncio
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.engine import dispose_engine
from app.scheduler.jobs import run_scheduler_tick

logger = get_logger(__name__)


async def scheduler_loop() -> None:
    """Periodic scheduler loop."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_JSON)
    stop_event = asyncio.Event()

    def _handle_stop(*_args) -> None:
        logger.info("scheduler_shutdown_signal_received")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_stop)
        except (ValueError, OSError):
            pass

    logger.info("scheduler_started")
    try:
        while not stop_event.is_set():
            try:
                await run_scheduler_tick()
            except Exception as exc:
                logger.exception("scheduler_tick_error", error=str(exc))
            await asyncio.sleep(5.0)
    finally:
        await dispose_engine()
        logger.info("scheduler_stopped")


if __name__ == "__main__":
    asyncio.run(scheduler_loop())
