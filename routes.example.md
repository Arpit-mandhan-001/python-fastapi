# API Routes Testing Guide (`routes.example.md`)

- **Base URL:** `http://localhost:8000`
- **Swagger UI:** `http://localhost:8000/docs`

---

## How Authorization Works (Read First!)

After calling `POST /auth/login`, you receive:
- `access_token` (short-lived JWT, **use this for all protected APIs including `GET /auth/me`**)
- `refresh_token` (only used for `POST /auth/refresh` and `POST /auth/logout`)

### Where to put the token for every protected route:
1. **In Swagger UI (`http://localhost:8000/docs`):**
   - Open the endpoint (e.g., `GET /auth/me`), click **Try it out**.
   - In the **`authorization`** parameter box, you **MUST** include the word `Bearer ` (with a space) before your token:
     ```text
     Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
     ```
   - *(If you paste only the raw token without `Bearer `, you will get `401 UNAUTHENTICATED`.)*
   - Alternatively, if using an **API Key**, leave `authorization` empty and paste your key into the **`X-API-Key`** box:
     ```text
     mk_1a2b3c4d.your_secret_part
     ```
2. **In `curl`:**
   ```bash
   -H "Authorization: Bearer <ACCESS_TOKEN>"
   ```
3. **In PowerShell (`Invoke-RestMethod`):**
   ```powershell
   $headers = @{ Authorization = "Bearer <ACCESS_TOKEN>" }
   Invoke-RestMethod -Uri "http://localhost:8000/auth/me" -Headers $headers
   ```

---

## 1. Health (`health`)

### `GET /health`
- **Auth / Headers:** None (Public)
- **Path / Query / Body:** None
- **Expected:** `200 OK` -> `{"status": "ok"}`

### `GET /ready`
- **Auth / Headers:** None (Public)
- **Path / Query / Body:** None
- **Expected:** `200 OK` if DB is up AND worker (`app.workers.runner`) sent a heartbeat within 60s; otherwise `503`.

---

## 2. Auth & Users (`auth`)

### `POST /auth/register`
- **Auth / Headers:** None (Public, rate-limited)
- **Body (`application/json`):**
  ```json
  {
    "email": "admin@marketing.local",
    "password": "Password123!",
    "role": "admin"
  }
  ```
  *(Allowed `role` values: `"viewer"`, `"marketer"`, `"manager"`, `"admin"`)*

### `POST /auth/login`
- **Auth / Headers:** None (Public, rate-limited)
- **Body (`application/json`):**
  ```json
  {
    "email": "admin@marketing.local",
    "password": "Password123!"
  }
  ```
- **Copy from response:** `access_token` (for `Authorization: Bearer <access_token>`) and `refresh_token`.

### `POST /auth/refresh`
- **Auth / Headers:** None (Public, rate-limited)
- **Body (`application/json`):**
  ```json
  {
    "refresh_token": "<REFRESH_TOKEN_FROM_LOGIN>"
  }
  ```

### `POST /auth/logout`
- **Auth / Headers:** None (Public)
- **Body (`application/json`):**
  ```json
  {
    "refresh_token": "<REFRESH_TOKEN_FROM_LOGIN>"
  }
  ```

### `GET /auth/me`
- **Auth / Headers (Required — Any Role):**
  - `Authorization`: `Bearer <ACCESS_TOKEN>` *(or `X-API-Key: <API_KEY>`)*
  - **In Swagger UI:** type `Bearer <ACCESS_TOKEN>` in the `authorization` box.
- **Path / Query / Body:** None

### `GET /auth/users`
- **Auth / Headers (Required — `admin`):**
  - `Authorization`: `Bearer <ADMIN_ACCESS_TOKEN>`
- **Path / Query / Body:** None

### `PATCH /auth/users/{user_id}`
- **Auth / Headers (Required — `admin`):**
  - `Authorization`: `Bearer <ADMIN_ACCESS_TOKEN>`
- **Path Parameter:** `user_id` = `<USER_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "role": "manager",
    "is_active": true
  }
  ```

### `POST /auth/api-keys`
- **Auth / Headers (Required — `admin`):**
  - `Authorization`: `Bearer <ADMIN_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "crm-sync-service",
    "role": "marketer"
  }
  ```
- **Note:** Save `plain_key` from the response (shown once); pass it in `X-API-Key` header.

### `GET /auth/api-keys`
- **Auth / Headers (Required — `admin`):**
  - `Authorization`: `Bearer <ADMIN_ACCESS_TOKEN>`
- **Path / Query / Body:** None

### `DELETE /auth/api-keys/{key_id}`
- **Auth / Headers (Required — `admin`):**
  - `Authorization`: `Bearer <ADMIN_ACCESS_TOKEN>`
- **Path Parameter:** `key_id` = `<API_KEY_UUID>`
- **Body:** None

---

## 3. Audit Logs (`audit`)

### `GET /audit-logs`
- **Auth / Headers (Required — `manager` or `admin`):**
  - `Authorization`: `Bearer <MANAGER_OR_ADMIN_ACCESS_TOKEN>`
- **Query Parameters (all optional):**
  - `target_type`: `customer`
  - `target_id`: `<CUSTOMER_UUID>`
  - `limit`: `50` (1–200)
  - `cursor`: `<NEXT_CURSOR_FROM_PREVIOUS_PAGE>`
- **Body:** None

---

## 4. Customers (`customers`)

### `POST /customers`
- **Auth / Headers (Required — `marketer`+):**
  - `Authorization`: `Bearer <MARKETER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "email": "alice@example.com",
    "first_name": "Alice",
    "last_name": "Smith",
    "phone": "+15551234567",
    "attributes": { "plan": "pro", "country": "US" },
    "tags": ["vip", "newsletter"],
    "consents": [
      { "channel": "email", "status": "opted_in", "source": "signup_form" }
    ]
  }
  ```

### `GET /customers`
- **Auth / Headers (Required — `viewer`+):**
  - `Authorization`: `Bearer <ACCESS_TOKEN>`
- **Query Parameters (all optional):**
  - `search`: `alice`
  - `tag`: `vip`
  - `channel`: `email` (`email` | `sms` | `push`)
  - `consent_status`: `opted_in` (`opted_in` | `opted_out`)
  - `limit`: `50` (1–200)
  - `cursor`: `<NEXT_CURSOR>`
- **Body:** None

### `GET /customers/{customer_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `customer_id` = `<CUSTOMER_UUID>`
- **Body:** None

### `PATCH /customers/{customer_id}`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `customer_id` = `<CUSTOMER_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "first_name": "Alicia",
    "attributes": { "plan": "enterprise" },
    "tags": ["vip", "enterprise"]
  }
  ```

### `DELETE /customers/{customer_id}`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `customer_id` = `<CUSTOMER_UUID>`
- **Body:** None

### `PUT /customers/{customer_id}/consents`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `customer_id` = `<CUSTOMER_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "channel": "email",
    "status": "opted_out",
    "source": "preference_center"
  }
  ```

### `GET /customers/{customer_id}/consents/events`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `customer_id` = `<CUSTOMER_UUID>`
- **Body:** None

---

## 5. Segments (`segments`)

### `POST /segments`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Pro VIPs",
    "description": "Customers with vip tag and pro plan",
    "rule_tree": {
      "op": "AND",
      "children": [
        { "field": "tag", "operator": "has_tag", "value": "vip" },
        { "field": "attributes.plan", "operator": "eq", "value": "pro" }
      ]
    }
  }
  ```

### `GET /segments`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `GET /segments/{segment_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `segment_id` = `<SEGMENT_UUID>`
- **Body:** None

### `PATCH /segments/{segment_id}`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `segment_id` = `<SEGMENT_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "description": "Updated description",
    "rule_tree": {
      "op": "OR",
      "children": [
        { "field": "tag", "operator": "has_tag", "value": "vip" },
        { "field": "email", "operator": "contains", "value": "@example.com" }
      ]
    }
  }
  ```

### `DELETE /segments/{segment_id}`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `segment_id` = `<SEGMENT_UUID>`
- **Body:** None

### `GET /segments/{segment_id}/count`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `segment_id` = `<SEGMENT_UUID>`
- **Body:** None

---

## 6. Templates (`templates`)

### `POST /templates`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Spring Promo",
    "channel": "email",
    "subject": "Big Savings, {{ first_name }}!",
    "body": "Hi {{ first_name }}, enjoy 20% off today.",
    "variables": ["first_name"]
  }
  ```

### `GET /templates`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `GET /templates/{template_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `template_id` = `<TEMPLATE_UUID>`
- **Body:** None

### `POST /templates/{template_id}/versions`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `template_id` = `<TEMPLATE_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "subject": "Updated Savings, {{ first_name }}!",
    "body": "Hi {{ first_name }}, enjoy 25% off today!",
    "variables": ["first_name"]
  }
  ```

### `POST /templates/{template_id}/preview`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `template_id` = `<TEMPLATE_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "version": 1,
    "context": { "first_name": "Alice" }
  }
  ```

---

## 7. Imports & Exports (`imports`)

### `POST /imports/customers`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Query Parameter:** `process_now=true` (default `true`; set `false` for background worker)
- **Body (`multipart/form-data`):** upload a `.csv` file under field name `file`:
  ```csv
  email,first_name,last_name,phone,tags
  jane@example.com,Jane,Doe,+15550001,"vip,newsletter"
  bad-email,Bad,Row,,
  ```

### `GET /imports`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `GET /imports/{job_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `job_id` = `<IMPORT_JOB_UUID>`
- **Body:** None

### `GET /imports/{job_id}/errors`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `job_id` = `<IMPORT_JOB_UUID>`
- **Body:** None

### `GET /imports/{job_id}/errors/download`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `job_id` = `<IMPORT_JOB_UUID>`
- **Body:** None

### `GET /imports/customers/export`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

---

## 8. Campaigns (`campaigns`)

### `POST /campaigns`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Spring Sale Launch",
    "channel": "email",
    "budget": 1500.00,
    "segments": [
      { "segment_id": "<SEGMENT_UUID>", "mode": "include" }
    ],
    "variants": [
      { "name": "Variant A", "template_version_id": "<TEMPLATE_VERSION_UUID>", "split_percent": 50 },
      { "name": "Variant B", "template_version_id": "<TEMPLATE_VERSION_UUID>", "split_percent": 50 }
    ]
  }
  ```

### `GET /campaigns`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Query Parameter (optional):** `status=draft` (`draft`|`scheduled`|`running`|`paused`|`completed`|`cancelled`)
- **Body:** None

### `GET /campaigns/{campaign_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`
- **Body:** None

### `PATCH /campaigns/{campaign_id}`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`
- **Body (`application/json` — `version` must match current DB version):**
  ```json
  {
    "name": "Spring Sale Launch v2",
    "version": 1
  }
  ```

### `POST /campaigns/{campaign_id}/transition`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "target_status": "paused"
  }
  ```

### `POST /campaigns/{campaign_id}/launch`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`
- **Body:** None

### `POST /campaigns/{campaign_id}/clone`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`
- **Body:** None

---

## 9. Messaging & Jobs (`messaging`)

### `GET /messages`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Query Parameters (optional):** `campaign_id=<UUID>`, `status=queued`, `limit=50`
- **Body:** None

### `POST /messages/{message_id}/retry`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Path Parameter:** `message_id` = `<MESSAGE_UUID>`
- **Body:** None

### `GET /jobs`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Query Parameters (optional):** `status=pending`, `job_type=<TYPE>`, `limit=50`
- **Body:** None

### `GET /jobs/{job_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `job_id` = `<JOB_UUID>`
- **Body:** None

### `POST /jobs/{job_id}/retry`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Path Parameter:** `job_id` = `<JOB_UUID>`
- **Body:** None

### `POST /jobs/{job_id}/cancel`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Path Parameter:** `job_id` = `<JOB_UUID>`
- **Body:** None

---

## 10. Tasks & Notifications (`tasks`)

### `POST /tasks`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "title": "Approve Spring Email Copy",
    "description": "Review subject line and CTA",
    "priority": "high",
    "due_date": "2026-12-20T12:00:00Z",
    "campaign_id": "<CAMPAIGN_UUID>"
  }
  ```

### `GET /tasks`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Query Parameters (optional):** `status=todo`, `campaign_id=<UUID>`, `assignee_id=<USER_UUID>`
- **Body:** None

### `GET /tasks/{task_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `task_id` = `<TASK_UUID>`
- **Body:** None

### `PATCH /tasks/{task_id}`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `task_id` = `<TASK_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "status": "done"
  }
  ```

### `POST /tasks/{task_id}/dependencies`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `task_id` = `<TASK_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "depends_on_id": "<OTHER_TASK_UUID>"
  }
  ```

### `POST /tasks/{task_id}/comments`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `task_id` = `<TASK_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "body": "Looks good to launch!"
  }
  ```

### `GET /tasks/{task_id}/comments`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `task_id` = `<TASK_UUID>`
- **Body:** None

### `GET /tasks/{task_id}/activity`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `task_id` = `<TASK_UUID>`
- **Body:** None

### `POST /task-templates`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Standard Campaign Checklist",
    "items": [
      { "title": "Draft Copy", "priority": "high", "relative_due_days": 2 },
      { "title": "QA Links", "priority": "medium", "relative_due_days": 4 }
    ]
  }
  ```

### `GET /task-templates`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `POST /task-templates/{template_id}/instantiate`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `template_id` = `<TASK_TEMPLATE_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "campaign_id": "<CAMPAIGN_UUID>"
  }
  ```

### `GET /notifications`
- **Auth / Headers (Required — Any Role):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `POST /notifications/{notification_id}/read`
- **Auth / Headers (Required — Any Role):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `notification_id` = `<NOTIFICATION_UUID>`
- **Body:** None

---

## 11. Automation & Sequences (`automation`)

### `POST /automation/rules`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Welcome New Customers",
    "trigger": "customer.created",
    "conditions": {},
    "action": {
      "type": "enroll_sequence",
      "sequence_id": "<SEQUENCE_UUID>"
    },
    "is_active": true
  }
  ```

### `GET /automation/rules`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `POST /automation/sequences`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Onboarding Drip",
    "channel": "email",
    "steps": [
      { "step_order": 1, "delay_minutes": 0, "template_version_id": "<TEMPLATE_VERSION_UUID>" },
      { "step_order": 2, "delay_minutes": 1440, "template_version_id": "<TEMPLATE_VERSION_UUID>" }
    ]
  }
  ```

### `GET /automation/sequences`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Body:** None

### `POST /automation/sequences/{sequence_id}/enroll`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `sequence_id` = `<SEQUENCE_UUID>`
- **Body (`application/json`):**
  ```json
  {
    "customer_id": "<CUSTOMER_UUID>"
  }
  ```

### `GET /automation/sequences/{sequence_id}/enrollments`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `sequence_id` = `<SEQUENCE_UUID>`
- **Body:** None

---

## 12. Webhooks (`webhooks`)

### `POST /webhooks/provider`
- **Auth / Headers (HMAC-SHA256 Signed — no Bearer token needed):**
  - `X-Webhook-Timestamp`: `<UNIX_TIMESTAMP_SECONDS>` (within 300s of now)
  - `X-Webhook-Signature`: `<HEX_HMAC_SHA256(WEBHOOK_SECRET, timestamp + "." + raw_body)>`
- **Body (`application/json`):**
  ```json
  {
    "event_id": "evt_12345",
    "message_id": "<MESSAGE_UUID>",
    "event_type": "opened",
    "metadata": { "user_agent": "Mozilla/5.0" }
  }
  ```

### `POST /webhooks/simulate` *(Easiest way to test webhooks in Swagger UI)*
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "message_id": "<MESSAGE_UUID>",
    "event_type": "clicked",
    "metadata": { "url": "https://example.com" }
  }
  ```

---

## 13. Analytics & Reports (`analytics`, `reports`)

### `GET /analytics/campaigns/{campaign_id}`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`

### `GET /analytics/campaigns/compare`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Query Parameters:** `campaign_ids=<UUID1>&campaign_ids=<UUID2>`

### `GET /analytics/campaigns/{campaign_id}/ab-winner`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`

### `GET /analytics/campaigns/{campaign_id}/timeseries`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `campaign_id` = `<CAMPAIGN_UUID>`

### `GET /analytics/customers/{customer_id}/score`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `customer_id` = `<CUSTOMER_UUID>`

### `POST /reports/definitions`
- **Auth / Headers (Required — `manager`+):** `Authorization: Bearer <MANAGER_ACCESS_TOKEN>`
- **Body (`application/json`):**
  ```json
  {
    "name": "Weekly Summary",
    "report_type": "campaign_summary",
    "schedule_cron": "0 8 * * 1",
    "params": {}
  }
  ```

### `GET /reports/definitions`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`

### `POST /reports/definitions/{definition_id}/run`
- **Auth / Headers (Required — `marketer`+):** `Authorization: Bearer <MARKETER_ACCESS_TOKEN>`
- **Path Parameter:** `definition_id` = `<REPORT_DEFINITION_UUID>`

### `GET /reports/runs`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Query Parameter (optional):** `definition_id=<REPORT_DEFINITION_UUID>`

### `GET /reports/runs/{run_id}/download`
- **Auth / Headers (Required — `viewer`+):** `Authorization: Bearer <ACCESS_TOKEN>`
- **Path Parameter:** `run_id` = `<REPORT_RUN_UUID>`
