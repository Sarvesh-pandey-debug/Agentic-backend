"""
Shared pytest fixtures — in-memory SQLite test DB + ASGI test client.
Each test gets a clean session with automatic rollback.
"""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db.database import Base, get_db
from app.main import app

# SQLite in-memory for speed — no Docker dependency
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="session")
async def engine():
    """Create tables once per test session."""
    _engine = create_async_engine(TEST_DB_URL, echo=False)
    # Import all model modules so Base knows about them
    from app.models import agent, log, message, workflow  # noqa: F401

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield _engine

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await _engine.dispose()


@pytest_asyncio.fixture
async def db(engine):
    """Fresh session per test; rolled back at teardown."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db: AsyncSession):
    """ASGI test client wired to the test DB session."""

    async def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


# ─── Reusable agent payload ───────────────────────────────────────────────────

AGENT_PAYLOAD = {
    "name": "Test Bot",
    "role": "Tester",
    "system_prompt": "You are a helpful test agent.",
    "model": "gpt-4o-mini",
    "temperature": 0.7,
    "max_tokens": 512,
    "tools": [],
    "skills": [],
    "guardrails": {},
    "memory_enabled": True,
    "memory_config": {},
    "schedule_enabled": False,
    "schedule_cron": None,
    "channels": [],
    "channel_config": {},
    "interaction_rules": {},
}
