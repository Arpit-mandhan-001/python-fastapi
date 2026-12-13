"""Seed script creating users per role, customers, tags, consents, segments, templates, and a campaign."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.core.enums import Channel, ConsentStatus, Role  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import all_models as _all_models  # noqa: F401, E402
from app.db.base import Base  # noqa: E402
from app.db.engine import dispose_engine, get_engine  # noqa: E402
from app.db.session import async_session_scope  # noqa: E402
from app.modules.auth.repository import AuthRepository  # noqa: E402
from app.modules.customers.repository import CustomerRepository  # noqa: E402
from app.modules.segments.repository import SegmentRepository  # noqa: E402
from app.modules.templates.repository import TemplateRepository  # noqa: E402

logger = get_logger(__name__)


async def seed(customer_count: int = 100) -> None:
    configure_logging("INFO", False)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_scope() as session:
        auth_repo = AuthRepository(session)
        for role in Role:
            email = f"{role.value}@marketing.local"
            if await auth_repo.get_user_by_email(email) is None:
                await auth_repo.create_user(
                    email=email,
                    password_hash=hash_password("Password123!"),
                    role=role.value,
                )
        logger.info("seed_users_ready")

        cust_repo = CustomerRepository(session)
        tags = await cust_repo.get_or_create_tags(["vip", "newsletter", "trial"])
        for i in range(1, customer_count + 1):
            email = f"customer{i}@example.com"
            if await cust_repo.get_active_by_email(email) is None:
                cust = await cust_repo.create(
                    email=email,
                    first_name=f"User{i}",
                    last_name="Sample",
                    phone=f"+1555000{i:04d}",
                    attributes={"plan": "pro" if i % 3 == 0 else "free", "ltv": i * 10},
                    tags=[tags[i % len(tags)]],
                )
                await cust_repo.upsert_consent(
                    customer_id=cust.id,
                    channel=Channel.EMAIL.value,
                    status=ConsentStatus.OPTED_IN.value if i % 5 != 0 else ConsentStatus.OPTED_OUT.value,
                    source="seed",
                )
        logger.info("seed_customers_ready", count=customer_count)

        seg_repo = SegmentRepository(session)
        if await seg_repo.get_by_name("VIP Customers") is None:
            await seg_repo.create(
                name="VIP Customers",
                description="Customers tagged vip",
                rule_tree={"op": "AND", "children": [{"field": "tag", "operator": "has_tag", "value": "vip"}]},
            )

        tmpl_repo = TemplateRepository(session)
        if await tmpl_repo.get_by_name("Welcome Email") is None:
            await tmpl_repo.create_template_with_v1(
                name="Welcome Email",
                channel=Channel.EMAIL.value,
                subject="Welcome, {{ first_name }}!",
                body="Hi {{ first_name }}, thanks for joining our platform.",
                variables=["first_name"],
            )
        logger.info("seed_segments_and_templates_ready")

    await dispose_engine()


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    asyncio.run(seed(count))
