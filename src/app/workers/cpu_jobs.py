import asyncio
from concurrent.futures import ProcessPoolExecutor

from app.modules.analytics.service import calculate_engagement_score

_executor: ProcessPoolExecutor | None = None


def get_process_pool() -> ProcessPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ProcessPoolExecutor(max_workers=2)
    return _executor


async def score_customers_cpu(
    metrics_list: list[tuple[str, int, int, int, int, int]],
) -> list[tuple[str, float, str]]:
    """Offload batch engagement scoring to a ProcessPoolExecutor (bypasses GIL).

    Accepts lightweight tuples of primitives (customer_id, delivered, opened, clicked, bounced, unsub).
    """
    loop = asyncio.get_running_loop()
    pool = get_process_pool()

    def _run_batch(items: list[tuple[str, int, int, int, int, int]]) -> list[tuple[str, float, str]]:
        out: list[tuple[str, float, str]] = []
        for cid, d, o, c, b, u in items:
            score, tier = calculate_engagement_score(
                delivered=d, opened=o, clicked=c, bounced=b, unsubscribed=u
            )
            out.append((cid, score, tier))
        return out

    return await loop.run_in_executor(pool, _run_batch, metrics_list)
