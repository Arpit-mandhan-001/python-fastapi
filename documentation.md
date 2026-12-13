# Marketing Operations Backend: Documentation

**Stack:** Python 3.12+, FastAPI, SQLAlchemy 2.x (async), Alembic, PostgreSQL (SQLite for local dev/tests), structlog, pytest

**Related files:**
- `explanation.md`: each milestone, deliverable, and user/role flow explained
- `project_overview.md`: short description of every file and module
- `routes.example.md`: example request bodies for every route
- `context.md` / `task.md`: agent handoff and milestone checklist
- `docs/indexes.md`, `docs/decisions/`: index strategy and architecture decision records (ADRs)

---

## 1. What This System Is

A backend for a small marketing team. It stores customers, groups them into segments, sends campaigns by email, SMS, or push through mock providers, tracks delivery through webhooks, manages team tasks, runs automations, and produces analytics and reports.

There is no frontend. You use it through the REST API or the Swagger UI at `/docs`.

---

## 2. Project Structure

```
marketing-operations-backend/
├── src/app/
│   ├── main.py              # App factory, middleware, routers, exception handlers
│   ├── core/                # config, logging, enums, errors, security, dependencies, rate_limit, pagination
│   ├── db/                  # engine, session, base model, mixins, all_models
│   ├── modules/             # 14 feature modules (models, schemas, repository, service, router)
│   ├── providers/           # Mock email / sms / push providers + registry
│   ├── events/              # Domain event bus + handlers
│   ├── workers/             # runner, send_worker, import_worker, cpu_jobs
│   └── scheduler/           # scheduler loop + periodic jobs
├── migrations/              # Alembic environment
├── scripts/                 # seed.py, loadtest/locustfile.py
├── tests/                   # unit/ and integration/
├── docs/                    # indexes.md, decisions/ADR-01..11
├── Dockerfile, docker-compose.yml, alembic.ini, pyproject.toml, requirements.txt
└── .env.example, .pre-commit-config.yaml, .github/workflows/ci.yml
```

### Layer rules
| Layer | Does | Never does |
| --- | --- | --- |
| Router | Parse HTTP input, check role, call one service method, return a Pydantic model | Write queries or business logic |
| Service | Business rules, transactions, audit, domain events | Import FastAPI |
| Repository | All SQLAlchemy queries | Call a service |
| Models | Table definitions | Contain logic |

---

## 3. Setup

### 3.1 Prerequisites
- Python 3.12 or newer (the `venv` was built with 3.13)
- Optional: PostgreSQL 16, or Docker

### 3.2 Install
```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

### 3.3 Environment variables (`.env`)
| Variable | Default | Meaning |
| --- | --- | --- |
| `APP_ENV` | `development` | With SQLite in development, tables are created automatically on startup |
| `LOG_LEVEL` | `INFO` | Log verbosity |
| `LOG_JSON` | `true` | `true` = JSON logs, `false` = coloured console logs |
| `DATABASE_URL` | `sqlite+aiosqlite:///./marketing_ops.db` | Use `postgresql+asyncpg://user:pass@host:5432/db` for Postgres |
| `JWT_SECRET_KEY` | (dev value) | Secret used to sign access tokens. **Change it in production.** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |
| `WEBHOOK_SECRET` | (dev value) | HMAC secret for provider webhooks |
| `WEBHOOK_REPLAY_WINDOW_SECONDS` | `300` | Webhooks older than this are rejected |
| `RATE_LIMIT_WINDOW_SECONDS` / `RATE_LIMIT_MAX_REQUESTS` | `60` / `20` | Limit for login, register, and refresh |
| `WORKER_POLL_INTERVAL_SECONDS` | `1.0` | How often the worker checks the queue |
| `WORKER_BATCH_SIZE` | `25` | Messages claimed per batch |
| `WORKER_MAX_CONCURRENCY` | `10` | Parallel provider calls per worker |
| `WORKER_STALE_LOCK_SECONDS` | `120` | A `sending` message older than this is returned to the queue |
| `WORKER_HEARTBEAT_TTL_SECONDS` | `60` | `/ready` fails if no worker heartbeat arrived within this time |
| `WORKER_MAX_ATTEMPTS` | `5` | Retries before a message is dead-lettered |
| `PROVIDER_SEED`, `PROVIDER_FAILURE_RATE`, `PROVIDER_BOUNCE_RATE` | `42`, `0.05`, `0.02` | Mock provider behaviour |
| `STORAGE_DIR` | `./storage` | Where uploaded CSVs, error reports, and reports are written |

### 3.4 Run (three terminals)
```powershell
# 1. API  ->  http://localhost:8000/docs
.\venv\Scripts\uvicorn.exe app.main:app --reload --app-dir src --port 8000

# 2. Worker (sending, imports, reaper, heartbeat)
$env:PYTHONPATH="src"; .\venv\Scripts\python.exe -m app.workers.runner

# 3. Scheduler (scheduled campaigns, overdue tasks, sequence steps)
$env:PYTHONPATH="src"; .\venv\Scripts\python.exe -m app.scheduler.scheduler
```

### 3.5 Seed demo data
```powershell
.\venv\Scripts\python.exe scripts/seed.py 100
```
This creates one user per role, all with password `Password123!`:
`viewer@marketing.local`, `marketer@marketing.local`, `manager@marketing.local`, `admin@marketing.local`.

### 3.6 Docker
```powershell
docker compose up --build
```
Starts `postgres`, runs migrations, then starts `api`, `scheduler`, and two `worker` replicas.

---

## 4. Authentication and Authorization

### 4.1 Two ways to authenticate
| Method | Header | Used by |
| --- | --- | --- |
| JWT access token | `Authorization: Bearer <token>` | Human users after `/auth/login` |
| API key | `X-API-Key: mk_xxxx.secret` | External systems; created by an admin |

### 4.2 Token lifecycle
1. `POST /auth/login` returns an `access_token` (15 min) and a `refresh_token` (7 days).
2. When the access token expires, `POST /auth/refresh` returns a new pair. The old refresh token is revoked.
3. If an already-used refresh token is presented again, the whole token family is revoked (protection against stolen tokens).
4. `POST /auth/logout` revokes the family.

### 4.3 Roles (each role includes everything below it)
| Role | Level | Summary |
| --- | --- | --- |
| `viewer` | 1 | Read only |
| `marketer` | 2 | Manage customers, segments, templates, campaigns (drafts), imports, tasks |
| `manager` | 3 | Launch and transition campaigns, audit logs, automation, task templates, retries, reports setup |
| `admin` | 4 | Manage users and API keys |

The full permission matrix is in `explanation.md`, section 4.

---

## 5. API Reference (summary)

Example bodies for every route are in `routes.example.md`. Minimum role is shown per route.

| Area | Routes | Min role |
| --- | --- | --- |
| Health | `GET /health`, `GET /ready` | public |
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | public (rate limited) |
| | `GET /auth/me` | any authenticated |
| | `GET /auth/users`, `PATCH /auth/users/{id}`, `POST/GET /auth/api-keys`, `DELETE /auth/api-keys/{id}` | admin |
| Audit | `GET /audit-logs` | manager |
| Customers | `GET /customers`, `GET /customers/{id}`, `GET /customers/{id}/consents/events` | viewer |
| | `POST /customers`, `PATCH/DELETE /customers/{id}`, `PUT /customers/{id}/consents` | marketer |
| Segments | `GET /segments`, `GET /segments/{id}`, `GET /segments/{id}/count` | viewer |
| | `POST /segments`, `PATCH/DELETE /segments/{id}` | marketer |
| Templates | `GET /templates`, `GET /templates/{id}`, `POST /templates/{id}/preview` | viewer |
| | `POST /templates`, `POST /templates/{id}/versions` | marketer |
| Imports | `GET /imports`, `GET /imports/{id}`, `/errors`, `/errors/download`, `GET /imports/customers/export` | viewer |
| | `POST /imports/customers` | marketer |
| Campaigns | `GET /campaigns`, `GET /campaigns/{id}` | viewer |
| | `POST /campaigns`, `PATCH /campaigns/{id}`, `POST /campaigns/{id}/clone` | marketer |
| | `POST /campaigns/{id}/transition`, `POST /campaigns/{id}/launch` | manager |
| Messaging | `GET /messages`, `GET /jobs`, `GET /jobs/{id}` | viewer |
| | `POST /messages/{id}/retry`, `POST /jobs/{id}/retry`, `POST /jobs/{id}/cancel` | manager |
| Tasks | `GET /tasks`, `GET /tasks/{id}`, `/comments`, `/activity`, `GET /task-templates` | viewer |
| | `POST /tasks`, `PATCH /tasks/{id}`, `POST /tasks/{id}/dependencies`, `POST /tasks/{id}/comments`, `POST /task-templates/{id}/instantiate` | marketer |
| | `POST /task-templates` | manager |
| | `GET /notifications`, `POST /notifications/{id}/read` | any authenticated |
| Automation | `GET /automation/rules`, `GET /automation/sequences`, `GET /automation/sequences/{id}/enrollments` | viewer |
| | `POST /automation/sequences/{id}/enroll` | marketer |
| | `POST /automation/rules`, `POST /automation/sequences` | manager |
| Webhooks | `POST /webhooks/provider` | HMAC signature (no user auth) |
| | `POST /webhooks/simulate` | manager |
| Analytics | `GET /analytics/campaigns/{id}`, `/compare`, `/ab-winner`, `/timeseries`, `GET /analytics/customers/{id}/score` | viewer |
| Reports | `GET /reports/definitions`, `GET /reports/runs`, `GET /reports/runs/{id}/download` | viewer |
| | `POST /reports/definitions/{id}/run` | marketer |
| | `POST /reports/definitions` | manager |

### 5.1 Pagination
`GET /customers` and `GET /audit-logs` use cursor pagination. The response contains `items`, `has_more`, and `next_cursor`. Pass `?cursor=<next_cursor>` to get the next page.

### 5.2 Webhook signing
```
signature = hex( HMAC_SHA256( WEBHOOK_SECRET, "<timestamp>.<raw_body>" ) )
Headers:  X-Webhook-Timestamp: <unix seconds>
          X-Webhook-Signature: <signature>
```
Use `POST /webhooks/simulate` to skip the signing step while testing.

---

## 6. Errors

Every error uses the same shape:
```json
{ "error": { "code": "EMAIL_CONFLICT", "message": "...", "details": {}, "request_id": "..." } }
```

| Status | Meaning | Example codes |
| --- | --- | --- |
| 401 | Not authenticated or bad token | `UNAUTHENTICATED`, `TOKEN_EXPIRED`, `INVALID_API_KEY`, `TOKEN_REUSE_DETECTED`, `INVALID_SIGNATURE`, `STALE_WEBHOOK` |
| 403 | Role too low | `FORBIDDEN` |
| 404 | Not found | `CUSTOMER_NOT_FOUND`, `CAMPAIGN_NOT_FOUND`, ... |
| 409 | Conflict or illegal state change | `EMAIL_CONFLICT`, `ILLEGAL_CAMPAIGN_TRANSITION`, `OPTIMISTIC_LOCK_CONFLICT`, `DEPENDENCY_CYCLE`, `INCOMPLETE_DEPENDENCIES` |
| 422 | Validation failed | `VALIDATION_ERROR`, `INVALID_SEGMENT_FIELD`, `MISSING_VARIANTS`, `TEMPLATE_RENDER_ERROR` |
| 429 | Rate limited | `RATE_LIMITED` |
| 500 | Unexpected error | `INTERNAL_ERROR` |

---

## 7. Logging and Debugging

- Every request gets an `X-Request-ID` (sent by you or generated). It is returned in the response header and included in every log line and every error body.
- Worker logs include `worker_id`.
- Logs are JSON by default. Set `LOG_JSON=false` for readable console output.

**To debug a failed request:** copy the `request_id` from the error response and search the API logs for it. You will see `http_request_started`, the service events (for example `customer_email_conflict`, `rbac_forbidden`, `campaign_illegal_transition`), `db_session_rollback`, `domain_error`, and `http_request_completed`.

**Useful log events:**
| Area | Events |
| --- | --- |
| HTTP | `http_request_started`, `http_request_completed`, `domain_error`, `request_validation_error`, `unhandled_exception` |
| Auth | `auth_login_success`, `auth_login_failed`, `auth_refresh_rotated`, `auth_refresh_token_reuse_detected`, `rbac_forbidden`, `rate_limit_exceeded` |
| Campaigns | `campaign_created`, `campaign_status_transitioned`, `campaign_launched`, `campaign_illegal_transition` |
| Sending | `send_worker_claimed_batch`, `provider_send_attempted`, `message_sent`, `message_retry_scheduled`, `message_dead_lettered`, `message_blocked_by_consent`, `reaper_reset_stale_messages` |
| Webhooks | `webhook_event_processed`, `webhook_duplicate_ignored`, `webhook_signature_mismatch` |
| Scheduler | `scheduler_tick_completed`, `scheduler_campaign_launch_failed`, `sequence_step_queued` |

---

## 8. Background Processes

| Process | Command | What it does each tick |
| --- | --- | --- |
| Worker | `python -m app.workers.runner` | Writes heartbeat, claims up to `WORKER_BATCH_SIZE` queued messages, sends them (max `WORKER_MAX_CONCURRENCY` in parallel, per-channel token bucket), processes pending CSV imports, and every 15 ticks resets stale `sending` messages |
| Scheduler | `python -m app.scheduler.scheduler` | Every 5 s: launches scheduled campaigns whose time has come, creates one overdue notification per task per day, advances due sequence steps |

Both are safe to run as multiple copies: claims use row locks, and notifications/jobs use unique keys.

---

## 9. Testing and Quality

```powershell
.\venv\Scripts\python.exe -m pytest -v      # 12 tests
.\venv\Scripts\ruff.exe check src tests     # lint
.\venv\Scripts\mypy.exe src                 # type check
```

| File | Covers |
| --- | --- |
| `tests/unit/test_core_logic.py` | Campaign state machine, segment compiler whitelist, dependency cycle detection, engagement score, webhook HMAC and replay window |
| `tests/integration/test_api_flows.py` | Health/readiness, RBAC 403, refresh rotation and reuse revocation, API keys, full campaign → worker → webhook → analytics → report flow, consent filtering, double-launch 409, 10x webhook replay, out-of-order events, task dependencies, automation sequence |
| `tests/integration/test_edge_cases.py` | Rate limit 429, CSV import with error report and export, reaper recovery of a crashed send |

Tests use a temporary SQLite database. CI (`.github/workflows/ci.yml`) runs ruff, mypy, and pytest on each push.

Load test (needs `pip install locust`):
```powershell
locust -f scripts/loadtest/locustfile.py --host http://localhost:8000
```

---

## 10. Known Limitations

- **PostgreSQL work not done yet:** no Alembic revision file has been generated, no `pg_trgm` search index exists, and no concurrency/`EXPLAIN ANALYZE` benchmarks have been run on real Postgres. On SQLite, `SKIP LOCKED` falls back to a plain select-then-update.
- **Open role on register:** `POST /auth/register` accepts any `role`, including `admin`. That's fine for local demos, but in production self-registration should be fixed to `viewer` and role changes left to admins.
- **Imports run inline by default:** `POST /imports/customers?process_now=true` processes the file inside the request. Pass `process_now=false` to let the worker process it in the background.
- **Report schedules are stored but not run:** `schedule_cron` is saved on report definitions, but the scheduler doesn't trigger reports yet. Run them manually with `POST /reports/definitions/{id}/run`.
- **Mock providers only:** email, SMS, and push are simulated.
