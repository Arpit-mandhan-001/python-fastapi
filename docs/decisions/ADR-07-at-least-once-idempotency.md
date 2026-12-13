# ADR-07: At-Least-Once Delivery with Idempotency

- **Status:** Accepted
- **Context:** Network calls to external messaging providers can time out or workers can crash mid-batch.
- **Decision:** Guarantee at-least-once processing using a stale-lock reaper, unique `(campaign_id, customer_id, channel)` message rows, and provider idempotency keys (`msg:{id}`).
- **Alternatives Considered:** Claiming exactly-once across external networks.
- **Consequences:** Honest delivery guarantee; relies on unique constraints and provider-side idempotency keys to prevent duplicate sends.
