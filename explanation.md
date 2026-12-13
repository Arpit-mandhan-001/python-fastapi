# Explanation: Milestones, Deliverables, and Application Flow

This file explains **what was built in each milestone**, **why each deliverable exists**, and **how users with each role move through the application**.

---

## 1. Overall High-Level Flow

The full journey of a marketing campaign, from login to analytics:

```mermaid
flowchart TD
    A["User logs in<br/>POST /auth/login"] --> B["Gets access token + refresh token"]
    B --> C["Marketer adds customers<br/>POST /customers or CSV import"]
    C --> D["Marketer builds a segment<br/>POST /segments"]
    D --> E["Marketer writes a template<br/>POST /templates"]
    E --> F["Marketer creates a draft campaign<br/>POST /campaigns"]
    F --> G["Manager launches it<br/>POST /campaigns/id/launch"]
    G --> H["Audience snapshot + queued messages<br/>(one transaction)"]
    H --> I["Worker claims messages,<br/>re-checks consent, calls provider"]
    I --> J["Provider sends webhooks<br/>delivered / opened / clicked"]
    J --> K["Webhook updates message status<br/>(idempotent, never goes backward)"]
    K --> L["Anyone views analytics<br/>GET /analytics/campaigns/id"]
    L --> M["Reports generated and downloaded"]
```

Running alongside this:
- **Scheduler** launches campaigns whose `scheduled_at` time has passed, creates overdue task notifications, and moves customers through automation sequences.
- **Tasks** let the team plan the work around a campaign (write copy, review, launch).
- **Automation** reacts to events. For example, when a new customer is created, they can be enrolled in a welcome sequence automatically.
- **Audit logs** record every customer create, update, delete, and consent change.

### System components

```mermaid
flowchart LR
    U["Users / API clients"] -->|HTTPS + JWT or API key| API["API process<br/>(FastAPI)"]
    P["Mock provider"] -->|signed webhooks| API
    API --> DB[("Database<br/>business data, messages, jobs")]
    W["Worker process(es)"] --> DB
    S["Scheduler process"] --> DB
    W -->|send| P
```

All processes share state only through the database. This is why any number of API instances or workers can run safely.

---

## 2. Login Flow (Same for Every Role)

```mermaid
sequenceDiagram
    participant U as User
    participant API
    participant DB
    U->>API: POST /auth/register {email, password, role}
    API->>DB: Store user with Argon2id password hash
    U->>API: POST /auth/login {email, password}
    API->>DB: Check rate limit, verify password
    API-->>U: access_token (15 min) + refresh_token (7 days)
    U->>API: Any request with Authorization: Bearer access_token
    API->>API: Decode JWT, read role, check require_role()
    API-->>U: 200 data, or 401 / 403
    U->>API: POST /auth/refresh {refresh_token}
    API->>DB: Revoke old token, store new hashed token
    API-->>U: New token pair
    U->>API: POST /auth/logout {refresh_token}
    API->>DB: Revoke whole token family
```

**Key points:**
- Login, register, and refresh are rate limited (20 per minute per IP by default). The 21st request returns `429`.
- If someone reuses an old refresh token (a sign it was stolen), every token in that login session is revoked.
- External systems skip login and use an `X-API-Key` header created by an admin.

---

## 3. Role Flows: What Each Role Can Do

Roles are cumulative: a **manager** can do everything a **marketer** can, and a marketer can do everything a **viewer** can.

### 3.1 Viewer (read only)

**Purpose:** Stakeholders, analysts, or new team members who need to see data but must not change anything.

**Typical flow:**
1. Log in.
2. Browse customers: `GET /customers?search=alice&tag=vip`.
3. Check segment sizes: `GET /segments/{id}/count`.
4. Preview templates with sample data: `POST /templates/{id}/preview`.
5. View campaigns and their messages: `GET /campaigns`, `GET /messages?campaign_id=...`.
6. View analytics: campaign metrics, compare campaigns, A/B winner, time series, customer engagement score.
7. View tasks, comments, and activity.
8. Download reports and import error files.
9. Read own notifications.

**Cannot:** create, edit, or delete anything. Any write returns `403 FORBIDDEN`.

### 3.2 Marketer (day-to-day operator)

**Purpose:** The person who builds campaigns.

**Typical flow:**
1. Log in.
2. **Add customers** one at a time (`POST /customers`, with tags, attributes, and consents) or in bulk (`POST /imports/customers` with a CSV).
3. **Fix bad import rows** by checking `GET /imports/{id}/errors` or downloading the error CSV.
4. **Update consent** when a customer opts out: `PUT /customers/{id}/consents`.
5. **Build segments** with rules, e.g. "tag is vip AND plan is pro": `POST /segments`.
6. **Write templates** with Jinja2 variables (`{{ first_name }}`). Each edit creates a new version, so old campaigns keep their original text.
7. **Create a draft campaign**: choose channel, include/exclude segments, and A/B variants whose splits add up to 100.
8. **Edit the draft** with `PATCH /campaigns/{id}`, sending the current `version` (prevents two people overwriting each other).
9. **Clone** a past campaign to reuse it.
10. **Plan work** with tasks: create tasks and subtasks, add dependencies, comment, mark done, or create a whole checklist from a task template.
11. **Enroll a customer** in a sequence manually.
12. **Run a report** from an existing definition.

**Cannot:** launch, pause, or cancel campaigns; view audit logs; create automation rules, sequences, or task templates; retry dead messages; manage users or API keys.

### 3.3 Manager (approver and controller)

**Purpose:** Team lead who approves and controls what goes out.

**Typical flow:**
1. Log in.
2. Review a marketer's draft campaign: `GET /campaigns/{id}`.
3. **Launch it**: `POST /campaigns/{id}/launch`. In one transaction, the system:
   - locks the campaign row so a double-click can't launch it twice,
   - selects customers in the included segments, minus excluded segments, who are not deleted and have opted in on this channel,
   - saves that list as a frozen snapshot (later segment edits don't change it),
   - assigns each customer to a variant according to the split,
   - creates one queued message per customer.
4. **Control the campaign**: `POST /campaigns/{id}/transition` to `paused`, `running`, `completed`, or `cancelled`. Illegal moves (e.g. `completed → running`) return `409`.
5. **Handle failures**: retry dead or failed messages (`POST /messages/{id}/retry`), and retry or cancel background jobs.
6. **Set up automation**: create sequences (multi-step drips) and rules such as "on `customer.created`, enroll in Welcome sequence".
7. **Create task templates** (reusable checklists) for the team.
8. **Review the audit trail**: `GET /audit-logs?target_type=customer&target_id=...`.
9. **Define reports**: `POST /reports/definitions`.
10. **Simulate provider webhooks** for demos and testing: `POST /webhooks/simulate`.

**Cannot:** manage users or API keys.

### 3.4 Admin (system owner)

**Purpose:** Owns access to the system.

**Typical flow:**
1. Log in.
2. **List users**: `GET /auth/users`.
3. **Change a user's role or deactivate them**: `PATCH /auth/users/{id}` with `{"role": "manager", "is_active": false}`. Deactivated users can't log in or refresh.
4. **Create API keys** for external systems: `POST /auth/api-keys`. The full key is shown **once**; only its hash is stored.
5. **Revoke API keys**: `DELETE /auth/api-keys/{id}`.
6. Do everything a manager can do.

### 3.5 External system (API key)

A CRM or data pipeline uses an API key with a role chosen by the admin (usually `marketer`). It sends `X-API-Key: mk_xxxx.secret` and can then do whatever that role allows, e.g. sync customers. Audit logs record it with `actor_type = api_key`.

### 3.6 Mock provider (webhooks)

Not a user. It posts signed events to `POST /webhooks/provider`. The signature and timestamp are checked; duplicates are ignored; status only moves forward.

---

## 4. Permission Matrix

✅ = allowed, — = not allowed

| Action | Viewer | Marketer | Manager | Admin |
| --- | :-: | :-: | :-: | :-: |
| Read customers, segments, templates, campaigns, messages, jobs, tasks, analytics, reports | ✅ | ✅ | ✅ | ✅ |
| Preview templates, download reports/import errors/customer export | ✅ | ✅ | ✅ | ✅ |
| Read own notifications | ✅ | ✅ | ✅ | ✅ |
| Create / edit / delete customers, update consent | — | ✅ | ✅ | ✅ |
| Import customers from CSV | — | ✅ | ✅ | ✅ |
| Create / edit / delete segments | — | ✅ | ✅ | ✅ |
| Create templates and new versions | — | ✅ | ✅ | ✅ |
| Create / edit / clone draft campaigns | — | ✅ | ✅ | ✅ |
| Create / update tasks, dependencies, comments, instantiate task template | — | ✅ | ✅ | ✅ |
| Enroll customer in sequence | — | ✅ | ✅ | ✅ |
| Run a report | — | ✅ | ✅ | ✅ |
| **Launch / pause / resume / complete / cancel campaigns** | — | — | ✅ | ✅ |
| Retry messages, retry/cancel jobs | — | — | ✅ | ✅ |
| Create automation rules and sequences | — | — | ✅ | ✅ |
| Create task templates | — | — | ✅ | ✅ |
| Create report definitions | — | — | ✅ | ✅ |
| View audit logs | — | — | ✅ | ✅ |
| Simulate webhooks | — | — | ✅ | ✅ |
| **Manage users and roles** | — | — | — | ✅ |
| **Create / list / revoke API keys** | — | — | — | ✅ |

---

## 5. Lifecycles

### 5.1 Campaign

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> scheduled
    draft --> cancelled
    scheduled --> running
    scheduled --> paused
    scheduled --> cancelled
    running --> paused
    running --> completed
    running --> cancelled
    paused --> running
    paused --> cancelled
    completed --> [*]
    cancelled --> [*]
```

`launch` on a draft moves it `draft → scheduled → running`. A campaign with `scheduled_at` in `scheduled` status is launched automatically by the scheduler when its time comes.

### 5.2 Message

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> sending: worker claims
    sending --> sent: provider OK
    sending --> queued: temporary error (backoff + jitter)
    sending --> failed: hard bounce or consent revoked
    sending --> dead: too many attempts
    sending --> queued: reaper (worker crashed)
    sent --> delivered: webhook
    delivered --> opened: webhook
    opened --> clicked: webhook
    dead --> queued: manager retry
    failed --> queued: manager retry
```

Because status has a rank (`queued < sending < sent < delivered < opened < clicked`), a late `delivered` webhook arriving after `clicked` is ignored.

### 5.3 Task

`todo → in_progress → review → done`. A task can't be marked `done` until every task it depends on is `done`. Adding a dependency that would create a loop (A needs B, B needs A) is rejected.

---

## 6. Milestones and Deliverables Explained

### Milestone 0: Foundation
**Goal:** A clean, configurable, observable base that every module builds on.

| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| `venv` + `requirements.txt` / `pyproject.toml` | Isolated Python environment and dependency list | Anyone can reproduce the setup |
| `core/config.py` | Typed settings from `.env` | Change behaviour without editing code |
| `core/logging.py` | Structured JSON logs with `request_id` / `worker_id` | Any failure can be traced end to end |
| `core/errors.py` | Domain errors + one JSON error format | Clients always get predictable errors |
| `core/security.py` | Argon2id, JWT, token hashing, API keys, HMAC | Credentials and webhooks are secure |
| `core/dependencies.py` | `get_current_actor`, `require_role()` | Permission checks are one line per route |
| `core/pagination.py` | Cursor encode/decode | Fast lists at any depth |
| `db/` | Async engine, per-request session, base model, timestamp and soft-delete mixins | Consistent tables; commit on success, rollback on error |
| `main.py` | App factory, request-ID middleware, routers | One place where the app is assembled |
| Alembic, `.env.example`, `.gitignore`, `docker-compose.yml`, `Dockerfile` | Migration setup and deployment files | Ready for real environments |

### Milestone 1: Health and Customers
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| `GET /health` | Process is alive | Liveness probe |
| `GET /ready` | DB reachable **and** a worker heartbeat in the last 60 s | Load balancer only sends traffic when the system can actually do work |
| Customer CRUD | Create, read, update, soft delete | Core data of the platform |
| Soft delete + partial unique email | `deleted_at` instead of real delete; email unique only among active customers | History is kept, and a deleted email can sign up again |
| Tags, attributes (JSON), consents | Flexible customer data and per-channel opt-in | Needed for segmentation and legal compliance |
| Consent history | Append-only `consent_events` | Proof of when and how consent changed |
| Search, filter, cursor pagination | `?search=`, `?tag=`, `?channel=&consent_status=` | Usable at 100k customers |
| `eligible_audience_query()` | The **only** function that selects who may receive a message | Consent can't be bypassed by accident |

### Milestone 2: Auth and Audit
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| Users with Argon2id | Secure password storage | Resistant to cracking |
| JWT access tokens | Short-lived (15 min) signed tokens | Stateless and fast checks |
| Rotating refresh tokens | Hashed, single-use, family revocation on reuse | Stolen tokens are contained |
| Four roles + `require_role()` | Viewer, marketer, manager, admin | Least privilege |
| API keys | Prefix lookup + SHA-256 hash, shown once | Safe machine access |
| Rate limiter | Sliding window stored in DB | Stops brute-force login across all API instances |
| Audit logs | Actor, action, target, changes, time; written in the same transaction | Accountability; no change without a record |

### Milestone 3: Segments, Templates, Imports
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| Segment rule tree | JSON `AND`/`OR` tree with whitelisted fields (`email`, `tag`, `attributes.*`, ...) | Non-developers can define audiences |
| Rule compiler | Converts the tree to SQLAlchemy, never raw SQL or `eval` | No SQL injection |
| Live count | `SELECT count(*)` in the DB | Accurate size before launching |
| Templates + immutable versions | Each edit makes a new version | Sent campaigns always match what was approved |
| Sandboxed preview | Jinja2 `SandboxedEnvironment` | Templates can't run dangerous code |
| CSV import jobs | Tracked job with totals, created and error counts | Bulk onboarding with visibility |
| Error report + export | Per-row errors, downloadable CSV, full customer CSV export | Fix bad data quickly |

### Milestone 4: Campaigns
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| State machine | One `ALLOWED` map and one `transition_campaign_status()` | Illegal moves are impossible (`409`) |
| Optimistic locking | `version` must match on update | Two editors can't silently overwrite each other |
| Atomic launch | Row lock + snapshot + variant split + queued messages in one transaction | No half-launched campaigns; no double launch |
| Audience snapshot | Frozen `campaign_audience` | Editing a segment after launch doesn't change who receives it |
| A/B variants | Splits that sum to 100 | Test which content performs better |
| Clone | Copy into a new draft | Reuse past campaigns |

### Milestone 5: Messaging, Providers, Workers
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| Provider protocol + mocks | Common `send()`; seeded email/SMS/push mocks with latency, failure, and bounce rates | Real providers can be plugged in later; tests are repeatable |
| Queue claim | `FOR UPDATE SKIP LOCKED` (Postgres) | Many workers, no duplicate claims |
| Consent re-check | Checked again right before each send | A mid-campaign unsubscribe stops delivery |
| Retry policy | Backoff + jitter for temporary errors; no retry for bounces; `dead` after max attempts | Resilient but not spammy |
| Reaper | Returns stuck `sending` messages to `queued` | Worker crashes lose nothing |
| Idempotency | Unique `(campaign, customer, channel)` + provider key `msg:{id}` | No duplicate sends |
| Concurrency controls | `Semaphore` (parallel calls) + token bucket (per-channel rate) | Respect provider limits |
| Heartbeat | Worker writes `worker_heartbeats` | Powers `/ready` |
| Job endpoints | List, inspect, retry, cancel | Operators can fix problems via API |

### Milestone 6: Tasks
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| Tasks + subtasks | Title, status, priority, due date, assignee, campaign, parent | Team planning around campaigns |
| Dependencies + cycle check | DFS before adding an edge | Prevents impossible task loops |
| Completion guard | Can't finish a task before its dependencies | Enforces correct order |
| Comments + activity | Discussion and append-only history | Collaboration and traceability |
| Task templates | Reusable checklist with relative due days | Standardised campaign process |
| Overdue notifications | Unique per task per day | Reminders without spam, even with repeated scheduler runs |

### Milestone 7: Automation, Webhooks, Scheduler
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| Domain event bus | `customer.created` published by customers, handled by automation | Modules react to each other without being tightly coupled |
| Automation rules | Trigger + action (`enroll_sequence` or `send_message`) | Marketing runs automatically |
| Sequences + enrollments | Steps with delays; progress stored in DB | Drip campaigns survive restarts |
| Signed webhook receiver | HMAC-SHA256 + 5-minute replay window | Only the real provider can update statuses |
| Idempotent events | Unique `event_id` | 10 replays = 1 delivery |
| Status precedence | Status never goes backward | Correct under out-of-order events |
| Unsubscribe handling | Webhook `unsubscribed` → consent set to `opted_out` | Compliance is automatic |
| Scheduler | Periodic: due campaigns, overdue tasks, sequence steps | Time-based features work without anyone clicking |

### Milestone 8: Analytics, Reports, Seed, Verification
| Deliverable | What it is | Why it matters |
| --- | --- | --- |
| Campaign metrics | Counts and delivery/open/click rates | Measure results |
| Compare campaigns | Side-by-side metrics | Pick what works |
| A/B winner | Best variant by click rate, then open rate | Data-driven content choices |
| Time series | Events per hour | See engagement over time |
| Engagement score | 0–100 score and tier (champion, engaged, casual, inactive) | Find best and inactive customers |
| CPU process pool | Scoring can run in `ProcessPoolExecutor` | Heavy maths doesn't slow the API |
| Reports | Definitions, runs, JSON file download | Shareable summaries |
| Seed script | Users per role, customers, tags, consents, segment, template | Instant demo data |
| Tests | 5 unit + 7 integration tests | Proof the guarantees hold |
| Docs + ADRs + CI | `documentation.md`, `explanation.md`, `docs/`, CI workflow, pre-commit, Locust file | Maintainable and reviewable |

---

## 7. End-to-End Example (copy this flow to demo)

1. Seed: `python scripts/seed.py 100`.
2. Log in as `marketer@marketing.local` / `Password123!`.
3. `GET /segments` → copy the "VIP Customers" id. `GET /segments/{id}/count` → see the size.
4. `GET /templates` → copy the "Welcome Email" `versions[0].id`.
5. `POST /campaigns` with the segment and one variant at `split_percent: 100`.
6. Log in as `manager@marketing.local`. `POST /campaigns/{id}/launch` → see `messages_queued`.
7. With the worker running, `GET /messages?campaign_id={id}` → statuses become `sent` (a few may retry, bounce, or fail; the mock is random but seeded).
8. `POST /webhooks/simulate` with a message id and `event_type: "clicked"`.
9. `GET /analytics/campaigns/{id}` and `/ab-winner` → see the click counted.
10. Log in as `viewer@marketing.local` and try `POST /customers` → `403`. Reading still works.
11. Log in as `admin@marketing.local` → `POST /auth/api-keys`, then call `GET /auth/me` with `X-API-Key`.
