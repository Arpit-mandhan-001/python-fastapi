# ADR-10: ProcessPoolExecutor for CPU-Bound Scoring

- **Status:** Accepted
- **Context:** Batch engagement scoring and heavy analytics computations can block the asyncio event loop or contend on Python's GIL.
- **Decision:** Offload pure CPU scoring (`calculate_engagement_score`) to `ProcessPoolExecutor` in `workers/cpu_jobs.py`, passing lightweight primitive tuples rather than ORM objects.
- **Alternatives Considered:** ThreadPoolExecutor or inline async execution.
- **Consequences:** Small process startup/IPC overhead, but avoids GIL contention and keeps the event loop responsive.
