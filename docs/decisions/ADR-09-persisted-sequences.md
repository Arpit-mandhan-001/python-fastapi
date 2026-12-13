# ADR-09: Persisted Sequence State

- **Status:** Accepted
- **Context:** Multi-step drip sequences span hours or days and must survive process restarts.
- **Decision:** Persist `sequence_enrollments` (`current_step`, `next_run_at`, `status`) in the database and advance due steps via periodic scheduler ticks.
- **Alternatives Considered:** Long-running in-memory asyncio coroutines.
- **Consequences:** Depends on scheduler polling interval for step precision, but sequences are completely resumable and crash-safe.
