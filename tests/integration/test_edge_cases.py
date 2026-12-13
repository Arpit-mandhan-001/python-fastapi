import uuid
from datetime import timedelta

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.enums import MessageStatus
from app.db.mixins import utc_now
from app.db.session import async_session_scope
from app.modules.customers.models import Customer
from app.modules.messaging.models import Message
from app.workers.send_worker import generate_worker_id, run_reaper
from tests.conftest import register_and_login


async def test_rate_limit_returns_429(client: httpx.AsyncClient, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "RATE_LIMIT_MAX_REQUESTS", 3)

    # Clear existing hits for a clean window by hitting /auth/login 4 times
    # Note: rate_limit uses client IP ('127.0.0.1' in httpx ASGITransport)
    # First ensure we clear or use a fresh window by monkeypatching window to 60s
    # and checking that by the 4th+ request we get 429
    statuses = []
    for _ in range(5):
        r = await client.post(
            "/auth/login",
            json={"email": "nonexistent_rl@example.com", "password": "wrong"},
        )
        statuses.append(r.status_code)
    assert 429 in statuses


async def test_csv_import_error_report_and_export(client: httpx.AsyncClient):
    marketer_h = await register_and_login(client, "imp_mkt@example.com", "marketer")
    unique_email = f"csv_{uuid.uuid4().hex[:6]}@example.com"
    csv_body = (
        "email,first_name,last_name,phone,tags\n"
        f"{unique_email},Jane,Doe,+15550001,\"vip,newsletter\"\n"
        "not-an-email,Bad,Row,,\n"
    ).encode()

    up = await client.post(
        "/imports/customers?process_now=true",
        headers=marketer_h,
        files={"file": ("customers.csv", csv_body, "text/csv")},
    )
    assert up.status_code == 201
    job = up.json()
    assert job["status"] == "completed"
    assert job["total"] == 2
    assert job["created_count"] == 1
    assert job["error_count"] == 1

    errs = await client.get(f"/imports/{job['id']}/errors", headers=marketer_h)
    assert errs.status_code == 200
    assert len(errs.json()) == 1
    assert errs.json()[0]["row_number"] == 2

    dl = await client.get(f"/imports/{job['id']}/errors/download", headers=marketer_h)
    assert dl.status_code == 200
    assert "not-an-email" in dl.text or "Invalid or missing email" in dl.text

    exp = await client.get("/imports/customers/export", headers=marketer_h)
    assert exp.status_code == 200
    assert unique_email in exp.text


async def test_reaper_recovers_stale_sending_message():
    # Insert a customer and a stale 'sending' message directly, then run reaper
    async with async_session_scope() as session:
        cust = Customer(email=f"reap_{uuid.uuid4().hex[:6]}@example.com")
        session.add(cust)
        await session.flush()
        msg = Message(
            campaign_id=None,
            customer_id=cust.id,
            channel="email",
            status=MessageStatus.SENDING.value,
            locked_by="crashed-worker",
            locked_at=utc_now() - timedelta(seconds=600),
        )
        session.add(msg)
        await session.flush()
        msg_id = msg.id

    reaped = await run_reaper(generate_worker_id())
    assert reaped >= 1

    async with async_session_scope() as session:
        refreshed = (
            await session.execute(select(Message).where(Message.id == msg_id))
        ).scalar_one()
        assert refreshed.status == MessageStatus.QUEUED.value
        assert refreshed.locked_by is None
