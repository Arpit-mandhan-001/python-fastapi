# ADR-08: Status Precedence for Webhook Events

- **Status:** Accepted
- **Context:** Provider webhooks (`sent`, `delivered`, `opened`, `clicked`) can arrive out of order or be replayed.
- **Decision:** Assign each `MessageStatus` a precedence rank (`MESSAGE_STATUS_RANK`) and only advance status when `target_rank > current_rank`, deduplicating on unique `event_id`.
- **Alternatives Considered:** Last-write-wins status updates.
- **Consequences:** Slightly more logic in webhook handling, but state transitions remain monotonic and immune to out-of-order deliveries.
