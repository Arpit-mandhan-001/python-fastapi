# ADR-05: Audit Logging in Service Layer

- **Status:** Accepted
- **Context:** Customer create, update, and delete operations must be audited reliably with actor and change details.
- **Decision:** Write `audit_logs` explicitly in the service layer within the same database transaction as the business mutation.
- **Alternatives Considered:** SQLAlchemy ORM event listeners or HTTP middleware.
- **Consequences:** Must be called explicitly in service methods, but provides clear, contextual, and strictly transactional audit records.
