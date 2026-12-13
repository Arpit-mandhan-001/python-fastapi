import asyncio
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.engine import dispose_engine
from app.workers.import_worker import process_pending_imports
from app.workers.send_worker import generate_worker_id, run_reaper, run_send_batch

logger = get_logger(__name__)


async def worker_loop() -> None:
    """Main background worker loop polling send queue, imports, and stale locks."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_JSON)
    worker_id = generate_worker_id()
    stop_event = asyncio.Event()

    def _handle_stop(*_args) -> None:
        logger.info("worker_shutdown_signal_received", worker_id=worker_id)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_stop)
        except (ValueError, OSError):
            pass

    logger.info("worker_started", worker_id=worker_id)
    tick = 0
    try:
        while not stop_event.is_set():
            try:
                await run_send_batch(worker_id)
                await process_pending_imports()
                if tick % 15 == 0:
                    await run_reaper(worker_id)
                tick += 1
            except Exception as exc:
                logger.exception("worker_loop_error", worker_id=worker_id, error=str(exc))
            await asyncio.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)
    finally:
        await dispose_engine()
        logger.info("worker_stopped", worker_id=worker_id)


if __name__ == "__main__":
    asyncio.run(worker_loop())
