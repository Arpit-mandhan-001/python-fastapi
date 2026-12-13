# Project Tasks & Milestones

This file tracks every milestone and its deliverables for the **Marketing Platform Backend**.
Agents: update checkboxes (`[x]`) and status notes here AND in `context.md` as each milestone is completed.

---

## Milestone 0: Environment & Project Foundation (Completed)
- [x] Create Python virtual environment (`venv`) and install dependencies (`pyproject.toml` / `requirements.txt`)
- [x] Configure `src/app/core/` (`config.py`, `logging.py`, `security.py`, `errors.py`, `dependencies.py`, `rate_limit.py`, `enums.py`, `pagination.py`)
- [x] Configure `src/app/db/` (`engine.py`, `session.py`, `base.py`, `mixins.py`, `all_models.py`)
- [x] Set up Alembic (`alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`)
- [x] Set up `src/app/main.py` (FastAPI app factory, request ID middleware, structured JSON logging, global exception handlers)
- [x] Create `.env.example`, `.gitignore`, and `docker-compose.yml`

## Milestone 1: Health & Customers (Completed)
- [x] `health` module: `GET /health` (liveness) and `GET /ready` (DB ping + worker heartbeat check)
- [x] `customers` module: CRUD, soft delete (`deleted_at`), partial unique index on `lower(email)`, tags, custom attributes (JSONB), consents, consent_events, keyset pagination `(created_at, id)`, search/filter

## Milestone 2: Auth & Audit (Completed)
- [x] `auth` module: Users (Argon2id), login, JWT access tokens, rotating hashed refresh tokens (family revocation on reuse), RBAC (`viewer`, `marketer`, `manager`, `admin`), API keys (prefix + SHA-256 hash), sliding-window rate limiter
- [x] `audit` module: Append-only `audit_logs` written transactionally on customer create/update/delete, query endpoints

## Milestone 3: Segments, Templates & Imports (Completed)
- [x] `segments` module: Rule tree JSONB validated against whitelist, SQLAlchemy expression compiler (no raw SQL/eval), live `SELECT count(*)` member count
- [x] `templates` module: `message_templates`, immutable `template_versions`, sandboxed Jinja2 safe preview
- [x] `imports` module: Tracked CSV import jobs (`import_jobs`, `import_errors`), chunked processing, downloadable error report, customer export

## Milestone 4: Campaigns (Completed)
- [x] `campaigns` module: State machine (`draft`, `scheduled`, `running`, `paused`, `completed`, `cancelled`) via single `transition_campaign_status()` function
- [x] Transactional launch (`FOR UPDATE`, single `eligible_audience_query(channel)`, `campaign_audience` snapshot, variant split assignment, queued `messages`, optimistic locking `version`)
- [x] Campaign clone endpoint

## Milestone 5: Messaging, Providers & Workers (Completed)
- [x] `providers` package: `Provider` protocol, deterministic seeded mock `email`, `sms`, `push` providers, channel registry
- [x] `messaging` module: `messages`, `message_events`, `jobs`, `worker_heartbeats` tables; `SKIP LOCKED` batch claim, consent re-check before send, exponential backoff + jitter, dead-letter (`dead`), reaper for stale `sending` rows, job inspection/retry/cancel endpoints
- [x] `workers` package: `runner.py`, `send_worker.py` (asyncio + Semaphore + TokenBucket), `import_worker.py`, `cpu_jobs.py` (ProcessPoolExecutor), worker heartbeat

## Milestone 6: Tasks (Completed)
- [x] `tasks` module: Tasks, subtasks (`parent_id`), DFS cycle detection on `task_dependencies`, dependency completion check, comments, append-only `task_activity`, `task_templates` & `task_template_items`, idempotent `notifications`

## Milestone 7: Automation, Webhooks & Scheduler (Completed)
- [x] `events` package: Internal domain event bus (`customer.created` -> automation handler)
- [x] `automation` module: `automation_rules`, `sequences`, `sequence_steps`, resumable `sequence_enrollments`
- [x] `webhooks` module: Signed HMAC-SHA256 receiver with replay window, idempotent `message_events` (`event_id` unique), status precedence rank, mock provider webhook simulator
- [x] `scheduler` package: Idempotent periodic checks (due campaigns, overdue tasks, sequence steps)

## Milestone 8: Analytics, Reports, Seed & Verification (Completed)
- [x] `analytics` module: Campaign metrics, campaign comparison, A/B winner, engagement score, time series
- [x] `reports` module: `report_definitions`, `report_runs`, report generation & download
- [x] `scripts/seed.py`: Seed users per role, customers, tags, consents, segments, templates
- [x] Tests (`tests/unit/`, `tests/integration/`): State machine, rule compiler, cycle detection, consent, webhook idempotency, auth roles, rate limit 429, CSV import/export, reaper recovery, API routes
- [x] Documentation & Ops: `context.md`, `project_overview.md`, `routes.example.md`, `task.md`, `docs/indexes.md`, `docs/decisions/ADR-01..11`, `Dockerfile`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `scripts/loadtest/locustfile.py`
- [x] Lint & Type Check: `ruff check` (0 errors) and `mypy src` (0 errors across 114 files)

## Remaining (Requires Live PostgreSQL)
- [ ] Generate and apply Alembic initial migration against live PostgreSQL (`alembic revision --autogenerate && alembic upgrade head`)
- [ ] Run PostgreSQL-specific concurrency & `EXPLAIN ANALYZE` benchmarks against live Postgres
