# ADR-11: Shared-Store Sliding-Window Rate Limiter

- **Status:** Accepted
- **Context:** Multiple stateless API instances behind a load balancer must enforce consistent rate limits on `/auth/login`, `/auth/register`, and `/auth/refresh`.
- **Decision:** Store rate-limit hit timestamps in the shared database (`rate_limit_hits` table) and prune/count within the sliding window.
- **Alternatives Considered:** In-memory per-process counters.
- **Consequences:** Adds a lightweight DB query per auth request, but enforces accurate limits across all API replicas without requiring Redis.
