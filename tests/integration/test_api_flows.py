import json
import time
import uuid

import httpx
from tests.conftest import register_and_login

from app.core.security import sign_webhook_payload
from app.scheduler.jobs import run_scheduler_tick
from app.workers.send_worker import generate_worker_id, run_send_batch


async def test_health_and_readiness(client: httpx.AsyncClient):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    # Before any worker heartbeat, readiness returns 503
    r_ready = await client.get("/ready")
    assert r_ready.status_code == 503

    # Run one worker batch (records heartbeat) -> readiness becomes 200
    await run_send_batch(generate_worker_id())
    r_ready2 = await client.get("/ready")
    assert r_ready2.status_code == 200
    assert r_ready2.json()["status"] == "ready"


async def test_auth_refresh_reuse_and_rbac(client: httpx.AsyncClient):
    viewer_h = await register_and_login(client, "viewer_test@example.com", "viewer")
    marketer_h = await register_and_login(client, "marketer_test@example.com", "marketer")
    admin_h = await register_and_login(client, "admin_test@example.com", "admin")

    # Viewer write protection -> 403
    r_forbid = await client.post(
        "/customers",
        headers=viewer_h,
        json={"email": "blocked@example.com"},
    )
    assert r_forbid.status_code == 403
    assert r_forbid.json()["error"]["code"] == "FORBIDDEN"

    # Refresh token rotation + reuse detection
    login_r = await client.post(
        "/auth/login",
        json={"email": "marketer_test@example.com", "password": "Password123!"},
    )
    rt1 = login_r.json()["refresh_token"]
    ref1 = await client.post("/auth/refresh", json={"refresh_token": rt1})
    assert ref1.status_code == 200
    rt2 = ref1.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing rt1 revokes the family, so rt2 also stops working
    reuse = await client.post("/auth/refresh", json={"refresh_token": rt1})
    assert reuse.status_code == 401
    after_revoke = await client.post("/auth/refresh", json={"refresh_token": rt2})
    assert after_revoke.status_code == 401

    # API key creation and authentication
    key_r = await client.post(
        "/auth/api-keys",
        headers=admin_h,
        json={"name": "ci-system", "role": "marketer"},
    )
    assert key_r.status_code == 201
    plain_key = key_r.json()["plain_key"]
    me_r = await client.get("/auth/me", headers={"X-API-Key": plain_key})
    assert me_r.status_code == 200
    assert me_r.json()["actor_type"] == "api_key"
    assert marketer_h["Authorization"].startswith("Bearer ")


async def test_full_campaign_worker_webhook_and_analytics_flow(client: httpx.AsyncClient):
    marketer_h = await register_and_login(client, "mkt_flow@example.com", "marketer")
    manager_h = await register_and_login(client, "mgr_flow@example.com", "manager")

    # 1. Create customers (one opted_in, one opted_out)
    c1 = await client.post(
        "/customers",
        headers=marketer_h,
        json={
            "email": "alice_flow@example.com",
            "first_name": "Alice",
            "tags": ["vip"],
            "consents": [{"channel": "email", "status": "opted_in", "source": "web"}],
        },
    )
    assert c1.status_code == 201
    c1_id = c1.json()["id"]

    c2 = await client.post(
        "/customers",
        headers=marketer_h,
        json={
            "email": "bob_flow@example.com",
            "first_name": "Bob",
            "tags": ["vip"],
            "consents": [{"channel": "email", "status": "opted_out", "source": "web"}],
        },
    )
    assert c2.status_code == 201

    # Soft delete & email reuse test
    c_del = await client.post(
        "/customers",
        headers=marketer_h,
        json={"email": "reusable@example.com"},
    )
    assert c_del.status_code == 201
    del_id = c_del.json()["id"]
    assert (await client.delete(f"/customers/{del_id}", headers=marketer_h)).status_code == 204
    c_reused = await client.post(
        "/customers",
        headers=marketer_h,
        json={"email": "reusable@example.com"},
    )
    assert c_reused.status_code == 201

    # Audit logs recorded
    aud = await client.get(
        f"/audit-logs?target_type=customer&target_id={c1_id}",
        headers=manager_h,
    )
    assert aud.status_code == 200
    assert len(aud.json()["items"]) >= 1

    # 2. Segment + Template + Safe Preview
    seg = await client.post(
        "/segments",
        headers=marketer_h,
        json={
            "name": f"VIP Flow {uuid.uuid4().hex[:6]}",
            "rule_tree": {
                "op": "AND",
                "children": [{"field": "tag", "operator": "has_tag", "value": "vip"}],
            },
        },
    )
    assert seg.status_code == 201
    seg_id = seg.json()["id"]
    cnt = await client.get(f"/segments/{seg_id}/count", headers=marketer_h)
    assert cnt.status_code == 200
    assert cnt.json()["member_count"] >= 2

    tmpl = await client.post(
        "/templates",
        headers=marketer_h,
        json={
            "name": f"Promo {uuid.uuid4().hex[:6]}",
            "channel": "email",
            "subject": "Hi {{ first_name }}",
            "body": "Special offer for {{ first_name }}!",
            "variables": ["first_name"],
        },
    )
    assert tmpl.status_code == 201
    tv_id = tmpl.json()["versions"][0]["id"]

    # 3. Create & Launch Campaign
    camp = await client.post(
        "/campaigns",
        headers=marketer_h,
        json={
            "name": "Spring Sale",
            "channel": "email",
            "segments": [{"segment_id": seg_id, "mode": "include"}],
            "variants": [{"name": "A", "template_version_id": tv_id, "split_percent": 100}],
        },
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]

    launch = await client.post(f"/campaigns/{camp_id}/launch", headers=manager_h)
    assert launch.status_code == 200
    # Only Alice (opted_in) should be queued, not Bob (opted_out)
    assert launch.json()["messages_queued"] == 1

    # Double launch rejected with 409
    launch2 = await client.post(f"/campaigns/{camp_id}/launch", headers=manager_h)
    assert launch2.status_code == 409

    # 4. Run send worker
    processed = await run_send_batch(generate_worker_id())
    assert processed >= 1

    msgs = (await client.get(f"/messages?campaign_id={camp_id}", headers=marketer_h)).json()
    assert len(msgs) == 1
    msg_id = msgs[0]["id"]

    # 5. Signed Webhook + 10x Idempotent Replay
    event_payload = {
        "event_id": f"evt_{uuid.uuid4().hex}",
        "message_id": msg_id,
        "event_type": "clicked",
        "metadata": {"url": "https://example.com"},
    }
    raw_body = json.dumps(event_payload).encode("utf-8")
    ts = str(int(time.time()))
    sig = sign_webhook_payload(ts, raw_body)

    for i in range(10):
        wr = await client.post(
            "/webhooks/provider",
            content=raw_body,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Timestamp": ts,
                "X-Webhook-Signature": sig,
            },
        )
        assert wr.status_code == 200
        assert wr.json()["duplicate"] is (i > 0)

    # Out-of-order 'delivered' event must NOT downgrade 'clicked'
    older_payload = {
        "event_id": f"evt_old_{uuid.uuid4().hex}",
        "message_id": msg_id,
        "event_type": "delivered",
        "metadata": {},
    }
    raw_old = json.dumps(older_payload).encode("utf-8")
    sig_old = sign_webhook_payload(ts, raw_old)
    wr_old = await client.post(
        "/webhooks/provider",
        content=raw_old,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Timestamp": ts,
            "X-Webhook-Signature": sig_old,
        },
    )
    assert wr_old.status_code == 200
    assert wr_old.json()["new_message_status"] == "clicked"

    # 6. Analytics & Reports
    metrics = await client.get(f"/analytics/campaigns/{camp_id}", headers=marketer_h)
    assert metrics.status_code == 200
    assert metrics.json()["clicked"] == 1

    ab = await client.get(f"/analytics/campaigns/{camp_id}/ab-winner", headers=marketer_h)
    assert ab.status_code == 200
    assert ab.json()["winner_variant_name"] == "A"

    rep_def = await client.post(
        "/reports/definitions",
        headers=manager_h,
        json={"name": f"Daily {uuid.uuid4().hex[:6]}", "report_type": "campaign_summary"},
    )
    assert rep_def.status_code == 201
    rep_run = await client.post(
        f"/reports/definitions/{rep_def.json()['id']}/run",
        headers=marketer_h,
    )
    assert rep_run.status_code == 201
    assert rep_run.json()["status"] == "completed"


async def test_tasks_dependencies_and_automation(client: httpx.AsyncClient):
    marketer_h = await register_and_login(client, "task_mkt@example.com", "marketer")
    manager_h = await register_and_login(client, "task_mgr@example.com", "manager")

    t1 = (
        await client.post("/tasks", headers=marketer_h, json={"title": "Design Email"})
    ).json()["id"]
    t2 = (
        await client.post("/tasks", headers=marketer_h, json={"title": "Launch Campaign"})
    ).json()["id"]

    # t2 depends on t1
    dep = await client.post(
        f"/tasks/{t2}/dependencies",
        headers=marketer_h,
        json={"depends_on_id": t1},
    )
    assert dep.status_code == 200

    # Cycle t1 -> t2 rejected with 409
    cycle = await client.post(
        f"/tasks/{t1}/dependencies",
        headers=marketer_h,
        json={"depends_on_id": t2},
    )
    assert cycle.status_code == 409

    # Completing t2 while t1 is not done is blocked with 409
    blocked = await client.patch(
        f"/tasks/{t2}", headers=marketer_h, json={"status": "done"}
    )
    assert blocked.status_code == 409

    # Complete t1, then t2 succeeds
    assert (
        await client.patch(f"/tasks/{t1}", headers=marketer_h, json={"status": "done"})
    ).status_code == 200
    assert (
        await client.patch(f"/tasks/{t2}", headers=marketer_h, json={"status": "done"})
    ).status_code == 200

    # Automation rule + sequence + scheduler tick
    tmpl = (
        await client.post(
            "/templates",
            headers=marketer_h,
            json={
                "name": f"Welcome Seq {uuid.uuid4().hex[:6]}",
                "channel": "email",
                "subject": "Welcome!",
                "body": "Hello {{ first_name }}",
            },
        )
    ).json()
    tv_id = tmpl["versions"][0]["id"]
    seq = (
        await client.post(
            "/automation/sequences",
            headers=manager_h,
            json={
                "name": f"Onboarding {uuid.uuid4().hex[:6]}",
                "channel": "email",
                "steps": [{"step_order": 1, "delay_minutes": 0, "template_version_id": tv_id}],
            },
        )
    ).json()
    rule = await client.post(
        "/automation/rules",
        headers=manager_h,
        json={
            "name": f"Auto Welcome {uuid.uuid4().hex[:6]}",
            "trigger": "customer.created",
            "action": {"type": "enroll_sequence", "sequence_id": seq["id"]},
        },
    )
    assert rule.status_code == 201

    # Creating a customer triggers customer.created -> enrolls in sequence
    await client.post(
        "/customers",
        headers=marketer_h,
        json={"email": f"auto_{uuid.uuid4().hex[:6]}@example.com", "first_name": "Auto"},
    )
    tick = await run_scheduler_tick()
    assert tick["sequence_steps"] >= 1
