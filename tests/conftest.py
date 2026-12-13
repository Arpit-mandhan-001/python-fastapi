import os
import tempfile
from collections.abc import AsyncIterator

import httpx
import pytest

# Use a temporary SQLite database for isolated integration tests
_TEST_DB_FILE = os.path.join(tempfile.gettempdir(), "marketing_ops_test.sqlite")
if os.path.exists(_TEST_DB_FILE):
    os.remove(_TEST_DB_FILE)

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TEST_DB_FILE}"
os.environ["APP_ENV"] = "test"
os.environ["LOG_JSON"] = "false"
os.environ["RATE_LIMIT_MAX_REQUESTS"] = "500"
os.environ["STORAGE_DIR"] = os.path.join(tempfile.gettempdir(), "marketing_ops_storage")

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.db import all_models as _all_models  # noqa: F401, E402
from app.db.base import Base  # noqa: E402
from app.db.engine import dispose_engine, get_engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def setup_test_db() -> AsyncIterator[None]:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await dispose_engine()
    if os.path.exists(_TEST_DB_FILE):
        try:
            os.remove(_TEST_DB_FILE)
        except OSError:
            pass


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def register_and_login(
    client: httpx.AsyncClient, email: str, role: str
) -> dict[str, str]:
    await client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "role": role},
    )
    resp = await client.post(
        "/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
