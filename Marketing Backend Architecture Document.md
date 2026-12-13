# Marketing Platform Backend: Architecture Document

**Version:** 1.0  **Status:** Design baseline  **Stack:** Python 3.12.10, FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL, asyncio, threading, multiprocessing, pytest

## 1. Purpose and scope

This document describes the architecture of a backend for a small marketing team. It covers customer management, authentication, segments and templates, campaigns, a messaging engine with mock providers, task tracking, automation and webhooks, and analytics. There is no frontend. Everything is reachable through the REST API and its OpenAPI documentation. All email, SMS and push providers are mocked.

**Architectural drivers** (what shapes the design):

1. **Correctness over speed:** no duplicate sends, atomic launch, idempotent webhooks.
2. **Failure tolerance:** workers can crash, providers can retry, requests can race.
3. **Responsiveness:** heavy work (imports, analytics, sending) never blocks the API.
4. **Maintainability:** layered modules, typed code, migrations for every schema change.
5. **Demonstrability:** every guarantee can be shown through API calls and tests.

## 2. Architectural style

A **modular monolith with background processes**. One codebase and one database, deployed as several process types. This avoids the operational cost of microservices while keeping module boundaries clear enough to split later.

| Decision | Rationale |
| --- | --- |
| Monolith, not microservices | Small team, strong transactional needs across modules (launch touches campaigns, audience, messages) |
| PostgreSQL as source of truth and job queue | Queue operations share transactions with business data; `SKIP LOCKED` gives safe multi-worker claiming; one dependency to run |
| Feature modules, not global layers | Each module owns models, schemas, service, repository, router; easy to reason about and test |
| Persisted state over in-memory state | Sequences, jobs and imports survive restarts and are resumable |

## 3. System context

```
  +------------------+       HTTPS/JSON        +---------------------------+
  | Marketing users  | ----------------------> |                           |
  | (admin, manager, |                         |   Marketing Backend       |
  |  marketer,viewer)|                         |   (this system)           |
  +------------------+                         |                           |
  +------------------+   API key               |                           |
  | External systems | ----------------------> |                           |
  +------------------+                         |                           |
  +------------------+   signed webhooks       |                           |
  | Mock provider    | ----------------------> |                           |
  | simulator        | <---------------------- |   (mock send calls)       |
  +------------------+                         +-------------+-------------+
                                                             |
                                                             v
                                                    +-----------------+
                                                    |   PostgreSQL    |
                                                    +-----------------+
```

Actors: four human roles, system clients using API keys, and a mock provider acting as an external service that both receives send requests and posts webhook events.

## 4. Runtime view: processes

```
 +--------------------------+
 |  API process(es)         |  uvicorn + FastAPI, asyncio, AsyncSession (asyncpg)
 |  routes -> services ->   |  Handles HTTP, auth, validation, enqueues jobs,
 |  repositories            |  emits domain events
 +------------+-------------+
              |
              v
   +----------------------------------------------+
   |                 PostgreSQL                   |
   | business tables | jobs | messages | events   |
   +--------^------------------^------------------+
            |                  |
 +----------+------+   +-------+---------------------------+
 | Scheduler (x1,  |   | Worker processes (xN)             |
 | safe if >1)     |   |  - send worker (asyncio inside)   |
 | finds due work, |   |  - import worker (thread for file)|
 | enqueues jobs   |   |  - report/analytics worker        |
 +-----------------+   |      -> ProcessPoolExecutor (CPU) |
                       +-----------------------------------+
```

| Process | Responsibility | Scaling |
| --- | --- | --- |
| API | Serve requests, never run heavy work | Horizontal (stateless) |
| Scheduler | Detect due campaigns, overdue tasks, sequence steps, scheduled reports; enqueue idempotent jobs | 1 active; extras are harmless because enqueue uses unique keys |
| Send worker | Claim queued messages, call providers, record results | Horizontal (SKIP LOCKED) |
| Import worker | Process CSV imports as tracked jobs | Horizontal |
| Analytics worker | Aggregation, scoring, report generation, offloads CPU to a process pool | Horizontal |

The API is **stateless**: all shared state lives in PostgreSQL, so any number of API instances can run behind a load balancer.

## 5. Layered code architecture

```
 Route (HTTP only)
   | validated Pydantic input
   v
 Service (business rules, transactions, audit, domain events)
   |
   v
 Repository (all SQLAlchemy queries)
   |
   v
 Models (SQLAlchemy 2.x) -> PostgreSQL
```

**Rules:**

- Routes parse, validate, call one service method, and shape the response. No queries, no business logic.
- Services never import FastAPI. They receive a session and the current actor.
- Repositories are the only place where SQL/ORM queries are written.
- Authorization is done through **reusable dependencies**, for example `require_role(Role.manager)`, not `if` checks in handlers.
- Request and response bodies are always Pydantic models. ORM objects are not returned directly.
- Dependencies flow downward only. A repository never calls a service.

### Repository layout

```
src/app/
  main.py                  # app factory, routers, middleware, exception handlers
  core/                    # config, logging, security, errors, dependencies, rate limiting
  db/                      # engine, session, base model, mixins (timestamps, soft delete)
  modules/
    customers/ auth/ audit/ segments/ templates/ imports/
    campaigns/ messaging/ tasks/ automation/ webhooks/
    analytics/ reports/ health/
      (each: models.py schemas.py repository.py service.py router.py)
  providers/               # base.py (Protocol), email.py, sms.py, push.py, registry.py
  workers/                 # runner.py, send_worker.py, import_worker.py, cpu_jobs.py
  scheduler/               # scheduler.py, jobs.py
  events/                  # bus.py, handlers/
migrations/versions/
scripts/                   # seed.py, loadtest/
tests/                     # unit/ integration/ concurrency/
docs/                      # architecture, ADRs, indexes, concurrency, performance
```

## 6. Module map and responsibilities

| Module | Milestone | Responsibility | Depends on |
| --- | --- | --- | --- |
| health | 1 | Liveness and readiness (DB ping, worker heartbeat) | db |
| customers | 1 | CRUD, soft delete, tags, custom attributes, consents, search/filter/pagination | db, audit |
| auth | 2 | Users, login, token refresh and revoke, roles, API keys, rate limit | db |
| audit | 2 | Append-only audit log for customer create/update/delete | db |
| segments | 3 | Rule trees compiled to SQL, live member count | customers |
| templates | 3 | Message templates, immutable versions, safe preview | customers |
| imports | 3 | Tracked CSV import jobs, error report, export | customers, jobs |
| campaigns | 4 | Lifecycle, audience selection, snapshot, variants, clone | segments, templates, customers |
| messaging | 5 | Message queue, workers, providers, retries, job endpoints | campaigns, providers |
| tasks | 6 | Tasks, subtasks, comments, dependencies, templates, notifications | campaigns, auth |
| automation | 7 | Event-triggered messages, sequences, enrollments | messaging, events |
| webhooks | 7 | Signed receiver, simulator, idempotent event handling | messaging |
| analytics | 8 | Metrics, comparison, A/B winner, engagement score, time series | messaging |
| reports | 8 | Scheduled report generation and download | analytics, jobs |

**Dependency direction:** later modules depend on earlier ones, never the reverse. Cross-module communication in the other direction goes through **domain events**, for example `customer.created` triggers a welcome sequence without the customers module knowing about messaging.

## 7. Data architecture

### 7.1 Conventions

- UUID or bigint primary keys (decide once and keep consistent). `created_at` and `updated_at` on all tables.
- Soft delete via `deleted_at` on customers. All default queries filter `deleted_at IS NULL`.
- Enums as PostgreSQL enums or constrained text; state values are defined in one place in code.
- Append-only tables for history: `audit_logs`, `consent_events`, `task_activity`, `message_events`.
- Every schema change goes through Alembic.

### 7.2 Entities by domain

**Customers**

| Table | Key columns | Constraints and notes |
| --- | --- | --- |
| customers | id, email, first\_name, last\_name, phone, attributes (JSONB), deleted\_at | Partial unique index on `lower(email)` where `deleted_at IS NULL` so deleted emails are reusable |
| tags | id, name | Unique name |
| customer\_tags | customer\_id, tag\_id | Composite primary key |
| consents | customer\_id, channel, status, source, updated\_at | Unique (customer\_id, channel) |
| consent\_events | customer\_id, channel, status, occurred\_at | Append-only history |

**Access and audit**

| Table | Key columns | Notes |
| --- | --- | --- |
| users | id, email, password\_hash, role, is\_active | Argon2id hash |
| refresh\_tokens | id, user\_id, token\_hash, expires\_at, revoked\_at, replaced\_by | Stored hashed; rotation and revocation |
| api\_keys | id, name, prefix, key\_hash, role, revoked\_at | Plain key shown once; lookup by prefix, verify by hash |
| audit\_logs | id, actor\_type, actor\_id, action, target\_type, target\_id, changes (JSONB), created\_at | Written in the same transaction as the change |

**Segments, templates, imports**

| Table | Key columns | Notes |
| --- | --- | --- |
| segments | id, name, rule\_tree (JSONB) | Rules are data, validated against a whitelist |
| message\_templates | id, name, channel, current\_version |  |
| template\_versions | id, template\_id, version, subject, body, variables | Immutable; unique (template\_id, version) |
| import\_jobs | id, status, total, processed, created\_count, error\_count, file\_path, error\_report\_path | Tracked job |
| import\_errors | job\_id, row\_number, field, message | Basis for downloadable report |

**Campaigns**

| Table | Key columns | Notes |
| --- | --- | --- |
| campaigns | id, name, channel, status, scheduled\_at, budget, owner\_id, version | `version` supports optimistic locking |
| campaign\_segments | campaign\_id, segment\_id, mode (include/exclude) |  |
| campaign\_variants | id, campaign\_id, template\_version\_id, split\_percent | Splits sum to 100 |
| campaign\_audience | campaign\_id, customer\_id, variant\_id | **Snapshot**; unique (campaign\_id, customer\_id) |

**Messaging**

| Table | Key columns | Notes |
| --- | --- | --- |
| messages | id, campaign\_id, customer\_id, channel, variant\_id, status, attempts, next\_attempt\_at, locked\_by, locked\_at, provider\_message\_id, last\_error | **Unique (campaign\_id, customer\_id, channel)**; index on (status, next\_attempt\_at) |
| message\_events | id, message\_id, event\_id, type, occurred\_at | Unique event\_id for idempotency |
| jobs | id, type, payload, status, run\_at, attempts, locked\_by, heartbeat\_at, unique\_key | Generic queue; unique\_key prevents duplicate enqueue |

**Tasks**

| Table | Key columns | Notes |
| --- | --- | --- |
| tasks | id, title, status, priority, due\_date, assignee\_id, campaign\_id, parent\_id | `parent_id` for subtasks |
| task\_dependencies | task\_id, depends\_on\_id | Cycle check before insert |
| task\_comments, task\_activity |  | Activity is append-only |
| task\_templates, task\_template\_items | title, relative\_due\_days | Blueprint separate from instance |
| notifications | id, user\_id, type, ref\_id, read\_at | Unique (type, ref\_id, day) for idempotent overdue alerts |

**Automation and analytics**

| Table | Key columns | Notes |
| --- | --- | --- |
| automation\_rules | trigger, conditions, action |  |
| sequences, sequence\_steps | order, delay, condition, template |  |
| sequence\_enrollments | customer\_id, sequence\_id, current\_step, next\_run\_at, status | Resumable persisted progress |
| report\_definitions, report\_runs | schedule, status, file\_path |  |

### 7.3 Indexing strategy

| Access pattern | Index | Reason |
| --- | --- | --- |
| Customer list default sort | B-tree (created\_at, id) partial `WHERE deleted_at IS NULL` | Keyset pagination without sorting |
| Email lookup / uniqueness | Unique partial on lower(email) | Conflict detection with soft delete |
| Name/email search | `pg_trgm` GIN | Fast ILIKE search |
| Status filter | B-tree on status (partial where useful) | Common filter |
| Tag filter | customer\_tags (tag\_id, customer\_id) | Join performance |
| Queue claim | messages (status, next\_attempt\_at) partial `WHERE status IN ('queued')` | Small hot index |
| Analytics | messages (campaign\_id, status); message\_events (message\_id, type) | Aggregate per campaign |

Every index must be backed by an `EXPLAIN ANALYZE` result stored in `docs/indexes.md`.

### 7.4 Pagination design

Keyset pagination on `(created_at, id)`. The cursor is an opaque base64 token of the last row's sort values. The query is `WHERE (created_at, id) < (:c, :i) ORDER BY created_at DESC, id DESC LIMIT n+1`. Cost is constant at any depth and stable under concurrent inserts. Offset pagination is rejected because cost grows with page number and rows can shift between pages.

## 8. Key behaviours

### 8.1 Campaign state machine

```
 draft --> scheduled --> running --> completed
   |           |   ^        |
   |           v   |        v
   |        paused-+     paused
   |           |            |
   +-----------+-----+------+
                     v
                 cancelled
```

Allowed transitions live in a single mapping:

```
ALLOWED = {
  draft:     {scheduled, cancelled},
  scheduled: {running, paused, cancelled},
  running:   {paused, completed, cancelled},
  paused:    {running, cancelled},
  completed: {},
  cancelled: {},
}
```

All status changes go through one `transition()` function. Illegal moves raise a domain error mapped to HTTP 409. Every transition has a test.

### 8.2 Launch (transactional snapshot)

1. Begin transaction.
2. `SELECT ... FROM campaigns WHERE id = :id FOR UPDATE` (blocks concurrent launches).
3. Validate transition and configuration (variants, template, schedule).
4. `INSERT INTO campaign_audience SELECT ...` from included segments minus excluded segments, using the **single eligibility query** that applies channel consent and `deleted_at IS NULL`.
5. Assign variants by split.
6. Insert one `messages` row per audience member with status `queued`.
7. Set status and bump `version`. Commit.

Any failure rolls back everything, leaving no partial state. Two concurrent launches: the second waits on the lock, then fails the transition check.

### 8.3 Consent enforcement

One function, `eligible_audience(channel)`, is the only way to build an audience. The send worker also **re-checks consent immediately before each send**, so a mid-send unsubscribe stops delivery. No other code path may select recipients.

### 8.4 Message lifecycle

```
 queued --claim--> sending --provider ok--> sent --webhook--> delivered --> opened --> clicked
   ^                  |                       
   |                  +--transient fail--> queued (backoff + jitter)
   |                  +--permanent fail--> failed
   |                  +--max attempts----> dead (dead-letter)
   +--reaper resets stale sending rows
```

Status has a **precedence rank**, so late or out-of-order events never move a message backward. Terminal flags (bounced, unsubscribed) are tracked separately.

### 8.5 Worker claim pattern

```sql
UPDATE messages SET status='sending', locked_by=:w, locked_at=now(), attempts=attempts+1
WHERE id IN (
  SELECT id FROM messages
  WHERE status='queued' AND next_attempt_at <= now()
  ORDER BY next_attempt_at LIMIT :batch
  FOR UPDATE SKIP LOCKED)
RETURNING *;
```

Multiple workers get disjoint batches without waiting on each other.

### 8.6 Delivery semantics and idempotency

The system provides **at-least-once** processing with idempotent effects:

- Unique key `(campaign_id, customer_id, channel)` means a customer cannot have two message rows for a campaign.
- The provider call carries an idempotency key derived from the message id.
- Crash recovery: a reaper finds `sending` rows whose `locked_at` is older than a timeout and returns them to `queued`. A retry cannot create a second row or a second logical send.
- Exactly-once across the network boundary is not claimed.

### 8.7 Retry policy

| Failure | Action |
| --- | --- |
| Timeout, 5xx, rate limited | Retry with exponential backoff plus jitter |
| Hard bounce, invalid address, consent revoked | No retry; mark failed |
| Attempts exceed max | `dead` (dead-letter); can be retried manually through the job API |

### 8.8 Webhook handling

1. Verify HMAC-SHA256 over timestamp plus raw body, with a short replay window.
2. Insert into `message_events` with unique `event_id`; on conflict, return 200 and do nothing.
3. Compute the new status as `max(current, event_rank)`; apply only if it advances.
4. Replaying one event ten times yields the same final state as one delivery.

### 8.9 Segment rule engine

Rules are a tree: `{op: AND|OR, children: [...]}` with leaves `{field, operator, value}`. A compiler maps whitelisted fields and operators to SQLAlchemy expressions. Raw SQL strings and `eval` are never used. Member counts run `SELECT count(*)` in the database. No in-memory filtering.

### 8.10 Task dependencies

Before inserting an edge A depends on B, run a DFS from B following dependencies. If A is reached, the edge would form a cycle and is rejected. Completing a task checks that all dependencies are `done`. Overdue detection is a scheduled job that inserts notifications with a unique key so repeats are harmless.

## 9. Concurrency architecture

| Concern | Mechanism | Why |
| --- | --- | --- |
| API request handling | asyncio | I/O bound |
| DB access in API | Async SQLAlchemy with asyncpg | Non-blocking |
| Concurrent provider calls in a worker | asyncio tasks bounded by `Semaphore` | Limit parallelism |
| Per-channel send rate | Token bucket in the worker | A rate limit is different from a concurrency limit |
| CSV parsing and file writes | Threads (`asyncio.to_thread`) | Blocking calls must not stall the loop |
| Multiple senders / imports | Separate OS processes | Isolation, crash safety, true parallelism |
| Analytics, scoring, report building | `ProcessPoolExecutor` | CPU work bypasses the GIL; pass IDs, not large objects |
| Periodic checks | Scheduler loop with idempotent jobs | Safe if two instances run |

Cross-process coordination uses **database state only** (row locks, status columns, unique constraints). There is no shared memory.

## 10. Security architecture

| Area | Design |
| --- | --- |
| Passwords | Argon2id |
| Access tokens | JWT, about 15 minutes, signed with a secret from env |
| Refresh tokens | Opaque random token, stored hashed, rotated on use, revocable; reuse of a rotated token revokes the family |
| API keys | Random key shown once; store prefix and SHA-256 hash; constant-time comparison |
| Authorization | RBAC via `require_role()` dependency factory. Viewer: read only. Marketer: manage customers, segments, campaigns. Manager: plus approvals and tasks admin. Admin: plus users and keys |
| Rate limiting | Sliding window on login, register and refresh, stored in a shared store (PostgreSQL table, or Redis if available) |
| Webhooks | HMAC signature, timestamp window, secret from env |
| Input safety | Pydantic validation, whitelisted rule fields, sandboxed Jinja2, parameterized queries only |
| Secrets | Environment variables only; `.env.example` committed, `.env` ignored |
| Audit | Actor, action, target, timestamp, change summary for customer create/update/delete |

**Status codes:** 401 unauthenticated, 403 forbidden role, 404 missing, 409 conflict or illegal transition, 422 validation, 429 rate limited.

## 11. Cross-cutting concerns

**Error format** (all errors):

```json
{ "error": { "code": "EMAIL_CONFLICT", "message": "...", "details": {}, "request_id": "..." } }
```

**Logging:** structured JSON via structlog. A middleware assigns or accepts `X-Request-ID`, stores it in a context variable, and every log line includes it, including worker logs for jobs triggered by a request (propagated through the job payload).

**Configuration:** `pydantic-settings`, typed, from environment variables.

**Session management:** one session per request via a yielding dependency; commit on success, roll back on exception, always close.

**Migrations:** Alembic autogenerate, reviewed by hand, one migration per schema change.

**Code quality:** type hints throughout, `ruff` for lint and format, `mypy` for types, pre-commit hooks, CI running lint, types and tests.

**Seed data:** `scripts/seed.py` creates users per role, 100,000 customers with tags and consents, segments, templates and sample campaigns.

## 12. Mock provider design

A common `Provider` protocol: `async send(message) -> SendResult`. Email, SMS and push implementations share it, so a real provider could replace a mock. Each mock is configurable (latency range, failure rate, bounce rate) with a **seeded random generator** for deterministic tests. Providers are resolved by channel through a registry.

## 13. Observability and health

- `GET /health`: process is alive.
- `GET /ready`: database reachable and at least one worker heartbeat within a threshold.
- Workers write heartbeats (jobs table or a dedicated table).
- Job inspection endpoints expose queue state, attempts, last error, retry and cancel.

## 14. Testing architecture

| Level | Scope | Approach |
| --- | --- | --- |
| Unit | Services, state machine, rule compiler, cycle detection, scoring | No database, fake repositories |
| Integration | Routes through DB | Separate test database; each test in a rolled-back transaction; `httpx.AsyncClient` |
| Concurrency | Double launch, two workers claiming, webhook replay, worker kill | Real Postgres, parallel tasks and subprocesses |
| Contract | Error format, status codes, role matrix | Parametrized tests |
| Load | List endpoint under 300 ms at 100k rows; import with live API; analytics at 500k messages | Locust or k6 |

Mock providers run with a fixed seed so failures reproduce.

## 15. Non-functional requirements and verification

| Requirement | Target | How verified |
| --- | --- | --- |
| Customer list latency | Under 300 ms at 100k rows | Seed plus timing test, EXPLAIN saved |
| Viewer write protection | Always 403 | Role-matrix tests |
| Import | 50k rows while API stays responsive | Concurrent latency test during import |
| Launch atomicity | No partial state | Fault-injection test |
| Audience isolation | Segment edits after launch have no effect | Integration test |
| No duplicates | Worker killed mid-batch loses and duplicates nothing | Kill test, count assertions |
| Webhook idempotency | 10 replays equals 1 | Replay test |
| Analytics load | 500k messages with no API latency degradation | Load test during report run |

## 16. Architecture decision records (summary)

| ID | Decision | Alternatives | Trade-off accepted |
| --- | --- | --- | --- |
| ADR-01 | Modular monolith | Microservices | Less independent scaling, far simpler transactions |
| ADR-02 | Postgres table as queue with SKIP LOCKED | Redis, Celery, RabbitMQ | Lower peak throughput, stronger consistency, fewer moving parts |
| ADR-03 | Keyset pagination | Offset | No random page jump |
| ADR-04 | Partial unique index for email | Unique on all rows | Needs Postgres-specific syntax |
| ADR-05 | Audit in service layer | SQLAlchemy events, middleware | Must be called explicitly, but clear and transactional |
| ADR-06 | Hashed, rotating refresh tokens | Stateless-only JWT | DB lookup on refresh, but revocable |
| ADR-07 | At-least-once plus idempotency | Exactly-once claim | Honest guarantee; relies on unique constraints |
| ADR-08 | Status precedence for events | Last-write-wins | Slightly more logic, correct under reordering |
| ADR-09 | Persisted sequence state | Long-running coroutines | Needs scheduler ticks, but resumable |
| ADR-10 | Process pool for CPU work, pass IDs | Threads | Process startup cost; avoids GIL and large pickling |
| ADR-11 | Shared-store rate limiter | In-memory counter | Extra storage hop; correct across instances |

Each ADR is later expanded to a short file in `docs/decisions/` with context, decision and consequences.

## 17. Deployment view

`docker-compose` runs: `postgres`, `api`, `scheduler`, `worker` (scalable replicas), and optionally `redis`. All use the same image with different commands. Configuration is injected through environment variables. Migrations run as a one-off step before start.

## 18. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Async SQLAlchemy lazy-load errors | Explicit eager loading; return Pydantic models; short sessions |
| Stuck `sending` messages after crash | Reaper with timeout; tested by kill scenario |
| Duplicate scheduler runs | Idempotent jobs with unique keys |
| Large imports exhausting memory | Stream upload, chunked processing, batch commits |
| Slow analytics hurting API | Run in worker and process pool; pre-aggregate if needed |
| Scope too large | Deliver by tier: core flow first, extras documented as future work |

## 19. Glossary

- **Idempotent:** doing it many times has the same effect as once.
- **Keyset pagination:** paging by the last seen sort key instead of a numeric offset.
- **Partial index:** an index covering only rows matching a condition.
- **SKIP LOCKED:** a Postgres clause that skips rows locked by other transactions.
- **Dead letter:** a terminal state for messages that exhausted retries.
- **Snapshot:** a frozen copy of the audience taken at launch.
- **GIL:** Python's global interpreter lock, which prevents threads from running Python code in parallel.
