# ADR-03: Keyset Pagination

- **Status:** Accepted
- **Context:** Customer and audit log tables can grow to 100k+ rows where `OFFSET` queries degrade linearly and shift under concurrent inserts.
- **Decision:** Use keyset pagination on `(created_at, id)` encoded as opaque base64 cursors.
- **Alternatives Considered:** `LIMIT/OFFSET` pagination.
- **Consequences:** No random page jumping by page number, but constant-time `O(1)` index seeks at any depth and stable results under concurrent writes.
