# Database Indexing Strategy

This document records the indexes defined across the ORM models and the target PostgreSQL access patterns they serve.

| Table | Index Name | Columns / Definition | Purpose |
| --- | --- | --- | --- |
| `customers` | `uq_customers_lower_email_active` | `UNIQUE (lower(email)) WHERE deleted_at IS NULL` | Enforces unique active emails while allowing deleted emails to be reused |
| `customers` | `ix_customers_created_at_id_active` | `(created_at, id) WHERE deleted_at IS NULL` | Constant-time keyset pagination without full-table sort |
| `customer_tags` | `ix_customer_tags_tag_customer` | `(tag_id, customer_id)` | Fast tag-filtered customer joins |
| `consents` | `uq_consents_customer_channel` | `UNIQUE (customer_id, channel)` | Single authoritative consent row per customer and channel |
| `messages` | `uq_messages_campaign_customer_channel` | `UNIQUE (campaign_id, customer_id, channel)` | Prevents duplicate campaign message rows per customer |
| `messages` | `ix_messages_queue_claim` | `(status, next_attempt_at) WHERE status = 'queued'` | Small hot partial index for `FOR UPDATE SKIP LOCKED` worker claims |
| `messages` | `ix_messages_campaign_status` | `(campaign_id, status)` | Fast per-campaign delivery metric aggregation |
| `message_events` | `ix_message_events_msg_type` | `(message_id, type)` | Fast event aggregation and engagement scoring |
| `rate_limit_hits` | `ix_rate_limit_bucket_created` | `(bucket_key, created_at)` | Fast sliding-window pruning and count |
| `audit_logs` | `ix_audit_logs_target` | `(target_type, target_id)` | Fast audit trail lookup per entity |
| `audit_logs` | `ix_audit_logs_created_at_id` | `(created_at, id)` | Keyset pagination on audit logs |

## PostgreSQL `EXPLAIN ANALYZE` Verification

Once connected to a live PostgreSQL database with seeded data (`scripts/seed.py 100000`), verify index usage with:

```sql
EXPLAIN ANALYZE
SELECT id, email, created_at
FROM customers
WHERE deleted_at IS NULL
ORDER BY created_at DESC, id DESC
LIMIT 51;

EXPLAIN ANALYZE
SELECT id FROM messages
WHERE status = 'queued' AND next_attempt_at <= now()
ORDER BY next_attempt_at ASC
LIMIT 25
FOR UPDATE SKIP LOCKED;
```
