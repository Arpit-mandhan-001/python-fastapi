# ADR-02: PostgreSQL Table as Job Queue with SKIP LOCKED

- **Status:** Accepted
- **Context:** Background message sending and scheduled jobs need reliable worker claiming without duplicate processing.
- **Decision:** Use PostgreSQL `messages` and `jobs` tables with `FOR UPDATE SKIP LOCKED` for multi-worker claiming.
- **Alternatives Considered:** Redis, Celery, RabbitMQ.
- **Consequences:** Lower peak throughput than dedicated message brokers, but atomic transactional enqueueing alongside business data and one fewer infrastructure dependency.
