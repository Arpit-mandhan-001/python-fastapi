# Project Overview

This document explains every part of the **Marketing Operations Backend** in simple, plain language (2 lines per component).

---

## Core Infrastructure (`src/app/core/`)
- **`config.py`**: Loads all environment settings (database URL, JWT secrets, worker timings, provider settings) into a typed object. Changing `.env` updates how the app runs without touching code.
- **`logging.py`**: Sets up structured JSON logging using `structlog` across the entire app and workers. Every log automatically carries the `request_id` or `worker_id` so you can trace any failure end-to-end.
- **`enums.py`**: Defines all allowed status values, roles, channels, and the campaign state machine transitions in one place. This prevents typos and keeps business rules consistent everywhere.
- **`errors.py`**: Defines custom domain errors (like 404 Not Found, 409 Conflict, 403 Forbidden) and global FastAPI error handlers. Every error returns the same clean JSON format with an error code and `request_id`.
- **`security.py`**: Handles password hashing (Argon2id), JWT creation/verification, opaque token hashing, API key generation, and webhook HMAC-SHA256 signatures. Keeps user credentials and external webhooks secure.
- **`dependencies.py`**: Authenticates incoming requests via Bearer JWT or `X-API-Key` header and builds an `Actor` object. Provides `require_role(...)` so routes can enforce Viewer/Marketer/Manager/Admin permissions cleanly.
- **`rate_limit.py`**: Implements a sliding-window rate limiter stored in the database (`rate_limit_hits` table). Protects `/auth/login`, `/auth/register`, and `/auth/refresh` from abuse even across multiple API servers.
- **`pagination.py`**: Provides keyset (cursor) pagination using base64-encoded `(created_at, id)` tokens. Keeps listing endpoints fast at any page depth without skipping or duplicating rows.

## Database Layer (`src/app/db/`)
- **`base.py`**: Defines the SQLAlchemy declarative base, consistent constraint naming rules, UUID primary key mixin, and cross-dialect `JSONType` (JSONB on PostgreSQL, JSON on SQLite). Ensures all tables follow the same structure.
- **`mixins.py`**: Provides reusable `created_at`/`updated_at` timestamp columns and `deleted_at` soft-delete column. Avoids repeating timestamp logic in every model.
- **`engine.py` & `session.py`**: Manages the async SQLAlchemy engine and provides `get_db()` for API routes and `async_session_scope()` for background workers. Automatically commits on success and rolls back on errors.
- **`all_models.py`**: Imports every module's SQLAlchemy models in one place. Guarantees Alembic migrations and table creation always see every table.

## Feature Modules (`src/app/modules/`)
Each module follows the strict layered pattern: **Router (HTTP) -> Service (Business Rules) -> Repository (DB Queries) -> Models (Tables)**.

### 1. `health`
- **`router.py`**: Exposes `GET /health` (is the API alive?) and `GET /ready` (is the database reachable and a worker heartbeat recent?). Used by load balancers and Docker health checks.

### 2. `auth`
- **`models.py` & `repository.py`**: Stores `users`, hashed `refresh_tokens` (with token family tracking), `api_keys`, and `rate_limit_hits`. Keeps all authentication data queries in one place.
- **`service.py` & `router.py`**: Handles registration, login, refresh token rotation (revoking the whole family if an old token is reused), logout, user role updates, and API key management. Protects every endpoint with RBAC.

### 3. `audit`
- **`models.py` & `repository.py`**: Stores append-only `audit_logs` recording who changed what, when, and what fields changed. Never updates or deletes historical entries.
- **`service.py` & `router.py`**: Records audit entries inside the same database transaction as customer changes and lets Managers query the audit trail.

### 4. `customers`
- **`models.py` & `repository.py`**: Stores `customers` (with soft delete and reusable active emails), `tags`, `customer_tags`, `consents`, and append-only `consent_events`. Also provides `eligible_audience_query()` as the single source of truth for channel consent.
- **`service.py` & `router.py`**: Manages customer CRUD, keyset-paginated search/filtering, consent updates, transactional audit logging, and emits `customer.created` domain events.

### 5. `segments`
- **`compiler.py`**: Converts JSON rule trees (`AND`/`OR` with whitelisted fields like `email`, `tag`, `attributes.*`) into safe SQLAlchemy expressions. Never uses raw SQL strings or `eval()`.
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Saves segment definitions and runs live `SELECT count(*)` queries in the database to count matching active customers.

### 6. `templates`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Stores `message_templates` and immutable `template_versions` (every edit creates a new version number). Renders safe previews using Jinja2's `SandboxedEnvironment`.

### 7. `imports`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Tracks CSV customer upload jobs (`import_jobs`) and row-level errors (`import_errors`), writes downloadable error CSVs, and exports active customers to CSV.

### 8. `campaigns`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Manages campaigns, include/exclude segments, A/B variants, and frozen `campaign_audience` snapshots. Enforces the campaign state machine, optimistic locking (`version`), and atomic launch (locking the campaign row, snapshotting eligible customers, and queuing messages in one transaction).

### 9. `messaging`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Manages outbound `messages`, idempotent `message_events`, generic `jobs`, and `worker_heartbeats`. Claims due messages with `SKIP LOCKED`, re-checks consent before sending, retries transient errors with exponential backoff, dead-letters exhausted messages, and exposes job/message inspection endpoints.

### 10. `tasks`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Manages marketing tasks, subtasks, comments, append-only activity logs, reusable task templates, and idempotent `notifications`. Uses DFS cycle detection before adding dependencies and blocks task completion until dependencies are `done`.

### 11. `automation`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Manages event-triggered `automation_rules` and multi-step `sequences` with resumable `sequence_enrollments`. Persists each customer's step progress in the database so sequences survive restarts.

### 12. `webhooks`
- **`schemas.py`, `service.py`, `router.py`**: Verifies incoming provider webhooks using HMAC-SHA256 and a replay timestamp window, deduplicates by `event_id`, and advances message status using precedence ranking (plus updates consent on unsubscribe). Includes a `/webhooks/simulate` endpoint for easy testing.

### 13. `analytics`
- **`schemas.py`, `service.py`, `router.py`**: Computes campaign delivery/open/click/bounce metrics, multi-campaign comparisons, A/B test winners, hourly event time series, and customer engagement scores.

### 14. `reports`
- **`models.py`, `repository.py`, `service.py`, `router.py`**: Stores `report_definitions` and `report_runs`, generates JSON summary reports to disk, and serves them via a download endpoint.

## Supporting Packages
- **`providers/` (`base.py`, `mock_base.py`, `email.py`, `sms.py`, `push.py`, `registry.py`)**: Defines a common `Provider` protocol and seeded deterministic mock providers for email, SMS, and push with configurable latency, failure, and bounce rates.
- **`events/` (`bus.py`, `handlers/automation.py`)**: Provides an in-process domain event bus so `customers` can emit `customer.created` and `automation` can react without creating circular module dependencies.
- **`workers/` (`runner.py`, `send_worker.py`, `import_worker.py`, `cpu_jobs.py`)**: Runs background processes for sending messages (with `Semaphore` concurrency + `TokenBucket` rate limiting), processing CSV imports, reaping stale locks, and offloading CPU scoring to `ProcessPoolExecutor`.
- **`scheduler/` (`scheduler.py`, `jobs.py`)**: Periodically checks for due scheduled campaigns, overdue tasks (creating idempotent daily notifications), and due sequence enrollment steps.
- **`migrations/` & `scripts/seed.py`**: Alembic database migration setup and a seed script that populates users for all 4 roles, sample customers, tags, consents, segments, and templates.
