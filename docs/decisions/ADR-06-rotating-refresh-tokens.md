# ADR-06: Hashed Rotating Refresh Tokens

- **Status:** Accepted
- **Context:** Short-lived JWTs need a secure refresh mechanism that can detect stolen tokens and support immediate revocation.
- **Decision:** Issue opaque random refresh tokens stored as SHA-256 hashes, rotated on every use, with full token-family revocation if a rotated token is reused.
- **Alternatives Considered:** Stateless-only long-lived JWTs.
- **Consequences:** Requires a database lookup on `/auth/refresh`, but enables instant logout and automatic compromise containment.
