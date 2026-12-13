# Agent Context & Handoff (`context.md`)

This document tells any agent (or developer) **what has been built**, **what architectural approach is followed**, **how to run and verify the project**, and **what remains for production/PostgreSQL deployment**.

---

## 1. Current Status: What Is Already Made & Done

All core milestones (Milestones 0 through 8) from `Marketing Backend Architecture Document.md` have been implemented:
- **Virtual Environment (`venv/`)**: Created with Python 3.13.1 and all dependencies installed from `requirements.txt` / `pyproject.toml`.
- **Core & Database (`src/app/core/`, `src/app/db/`)**:
  - Typed settings (`pydantic-settings`), structured JSON logging (`structlog`) with `X-Request-ID` & `worker_id` context propagation, unified JSON error format, Argon2id + JWT + rotating hashed refresh tokens + API key auth + RBAC `require_role()`, shared-store sliding-window rate limiter, keyset cursor pagination `(created_at, id)`, and async SQLAlchemy 2.x (`asyncpg` for PostgreSQL, `aiosqlite` for local dev/tests).
- **All 14 Feature Modules (`src/app/modules/`)**:
  1. `health` (`/health`, `/ready`)
  2. `auth` (`/auth/*` — register, login, refresh rotation + family revocation on reuse, logout, users, API keys)
  3. `audit` (`/audit-logs` — append-only transactional audit log)
  4. `customers` (`/customers/*` — CRUD, soft delete with reusable active email, tags, attributes, consents, consent history, `eligible_audience_query`)
  5. `segments` (`/segments/*` — whitelisted rule tree SQLAlchemy compiler, live DB `SELECT count(*)`)
  6. `templates` (`/templates/*` — immutable versions, sandboxed Jinja2 preview)
  7. `imports` (`/imports/*` — tracked CSV import jobs, downloadable error CSVs, customer CSV export)
  8. `campaigns` (`/campaigns/*` — state machine `transition_campaign_status`, optimistic locking `version`, atomic `launch` with `FOR UPDATE` + audience snapshot + message queuing, `clone`)
  9. `messaging` (`/messages/*`, `/jobs/*` — `SKIP LOCKED` claim on Postgres + SQLite fallback, stale `sending` reaper, exponential backoff + jitter, dead-lettering, job inspection/retry/cancel)
  10. `tasks` (`/tasks/*`, `/task-templates/*`, `/notifications/*` — subtasks, DFS dependency cycle detection, dependency completion guard, comments, append-only activity, idempotent daily overdue notifications)
  11. `automation` (`/automation/*` — event-triggered rules via `event_bus`, multi-step resumable sequences)
  12. `webhooks` (`/webhooks/provider`, `/webhooks/simulate` — HMAC-SHA256 + replay window, idempotent `event_id`, status precedence rank, unsubscribe consent sync)
  13. `analytics` (`/analytics/*` — campaign metrics, comparison, A/B winner, time series, customer engagement score)
  14. `reports` (`/reports/*` — report definitions, execution runs, JSON report download)
- **Supporting Systems**:
  - `src/app/providers/`: Seeded deterministic mock Email, SMS, Push providers + registry.
  - `src/app/events/`: In-process `DomainEventBus` + `customer.created` automation handler.
  - `src/app/workers/`: Send worker (`Semaphore` + per-channel `TokenBucket`), import worker, CPU `ProcessPoolExecutor` helper, and `runner.py`.
  - `src/app/scheduler/`: Idempotent periodic ticks for scheduled campaigns, overdue tasks, and sequence enrollments.
  - `migrations/` & `scripts/seed.py` & `docker-compose.yml`.
  - `tests/`: 12 unit and integration tests in `tests/unit/` and `tests/integration/` (including rate-limit `429`, CSV import/export, and reaper recovery).
  - `docs/`: `docs/indexes.md` and `docs/decisions/ADR-01..11`.
  - Ops & CI: `Dockerfile`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `scripts/loadtest/locustfile.py`.
  - `project_overview.md`, `routes.example.md`, `task.md`, `context.md`.

---

## 2. Architectural Approach Followed

1. **Modular Monolith with Strict Layering**:
   - `Router (HTTP & Pydantic validation)` -> `Service (business rules, transactions, audit, events)` -> `Repository (SQLAlchemy queries only)` -> `Models`.
   - Services never import FastAPI; repositories never call services.
2. **PostgreSQL-First, SQLite-Compatible**:
   - Models use cross-dialect `JSONType` (`JSONB` on PostgreSQL, `JSON` on SQLite) and `Uuid`.
   - `MessagingRepository.claim_due_messages` uses `FOR UPDATE SKIP LOCKED` on PostgreSQL and falls back to a standard `SELECT` + `UPDATE` on SQLite for local/CI testing without Docker/Postgres.
3. **Observability & Logging Everywhere**:
   - Every HTTP request, domain error, unhandled exception, auth event, audit record, campaign transition, worker batch, reaper run, webhook event, and scheduler tick emits structured `structlog` logs with `request_id` or `worker_id`.
4. **Correctness Guarantees**:
   - Refresh token reuse immediately commits family revocation before returning `401`.
   - Campaign launch locks the campaign row, snapshots eligible audience, and queues messages in one transaction.
   - Webhooks verify HMAC-SHA256, deduplicate on `event_id`, and advance status only if `target_rank > current_rank`.

---

## 3. What Remains / Next Steps for Any Agent

- [ ] **PostgreSQL + Alembic Initial Migration**: When connected to a live PostgreSQL database (via `docker-compose up -d postgres` or local Postgres), run:
  `.\venv\Scripts\alembic.exe revision --autogenerate -m "initial_schema"` and `.\venv\Scripts\alembic.exe upgrade head`.
- [ ] **PostgreSQL-Specific Concurrency & Load Verification**: Run concurrency tests (parallel `SKIP LOCKED` workers, double-launch race, `pg_trgm` GIN index `EXPLAIN ANALYZE` saved to `docs/indexes.md`, 100k row seed + latency benchmarks).
- [ ] **Lint & Type Check**: Run `.\venv\Scripts\ruff.exe check src tests` and `.\venv\Scripts\mypy.exe src` and address any warnings.

---

## 4. Quick Commands (Windows PowerShell)

```powershell
# Run tests
.\venv\Scripts\python.exe -m pytest -v

# Start API server (uses SQLite by default if .env is not set)
.\venv\Scripts\uvicorn.exe app.main:app --reload --app-dir src

# Start background worker
$env:PYTHONPATH="src"; .\venv\Scripts\python.exe -m app.workers.runner

# Start scheduler
$env:PYTHONPATH="src"; .\venv\Scripts\python.exe -m app.scheduler.scheduler

# Seed sample data
.\venv\Scripts\python.exe scripts/seed.py 100
```
