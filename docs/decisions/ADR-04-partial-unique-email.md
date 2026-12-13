# ADR-04: Partial Unique Index for Soft-Deleted Emails

- **Status:** Accepted
- **Context:** Customers are soft-deleted (`deleted_at`), and deleted customer emails must be reusable by new signups.
- **Decision:** Use a partial unique index on `lower(email) WHERE deleted_at IS NULL`.
- **Alternatives Considered:** Global unique constraint on `email` or hard deletes.
- **Consequences:** Requires partial-index syntax (supported by PostgreSQL and SQLite), while preserving historical referential integrity and allowing email reuse.
